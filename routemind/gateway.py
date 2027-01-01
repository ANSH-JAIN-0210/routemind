"""Opt-in local research gateway, not a public production service."""
import json, os, time, secrets
from threading import Lock
import sqlite3
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field
from .policy import Model, Router, context
from .release import Ledger
from .resilience import Breaker

app=FastAPI(title="RouteMind research gateway")
lock=Lock()
router=None
observations={}
MAX_PENDING=10000
breaker=Breaker()

def get_router():
    global router
    if router is None:
        router=Router([Model(**m) for m in json.loads(os.environ["ROUTEMIND_MODELS"])])
    return router

class Request(BaseModel):
    prompt: str=Field(min_length=1,max_length=20000)
    max_estimated_cost: float=Field(gt=0)
    max_estimated_latency_ms: float=Field(gt=0)
    max_tokens: int=Field(default=256,ge=1,le=1024)

class Feedback(BaseModel):
    request_id: str
    success: bool

def authenticate(authorization):
    key=os.getenv("ROUTEMIND_KEY")
    if not key or not secrets.compare_digest(authorization or "",f"Bearer {key}"):
        raise HTTPException(401,"invalid gateway credentials")

@app.get("/health")
def health(): return {"status":"ok","mode":"research"}

@app.post("/route")
async def route(req:Request,authorization:str|None=Header(default=None)):
    authenticate(authorization)
    group=context(req.prompt)
    with lock:
        try:
            release_id=os.getenv("ROUTEMIND_RELEASE_ID")
            if release_id:
                # Explicit release mode: fail closed; never bypass the audited map.
                db=os.environ["ROUTEMIND_RELEASE_DB"]
                selection=Ledger(db).decide(release_id,group)
                model=next((m for m in get_router().models if m.name==selection["model"]),None)
                if model is None or model.cost>req.max_estimated_cost or model.latency_ms>req.max_estimated_latency_ms:
                    raise ValueError("certified route unavailable within request estimates")
                selection.update(estimated_cost=model.cost,estimated_latency_ms=model.latency_ms)
            else:
                selection=get_router().select(group,req.max_estimated_cost,req.max_estimated_latency_ms)
        except ValueError as exc: raise HTTPException(422,str(exc)) from None
        except (KeyError, OSError, sqlite3.Error): raise HTTPException(503,"release controller unavailable") from None
    # Explicitly enabled to avoid accidental billing; no automatic retries.
    if os.getenv("ROUTEMIND_ENABLE_LIVE")!="1":
        return {"mode":"plan_only","decision":selection}
    from litellm import acompletion
    if not breaker.acquire(selection["model"]):
        raise HTTPException(503,"selected provider circuit open")
    started=time.monotonic()
    try:
        result=await acompletion(model=selection["model"],messages=[{"role":"user","content":req.prompt}],
                                 max_tokens=req.max_tokens,timeout=30,num_retries=0)
    except Exception:
        breaker.complete(selection["model"],False)
        raise HTTPException(502,"provider call failed") from None
    breaker.complete(selection["model"],True)
    request_id=secrets.token_urlsafe(18)
    with lock:
        if len(observations)>=MAX_PENDING: observations.pop(next(iter(observations)))
        observations[request_id]=(group,selection["model"])
    return {"mode":"live","request_id":request_id,"decision":selection,"answer":result.choices[0].message.content,
            "usage":result.usage.model_dump() if result.usage else None,"elapsed_ms":round((time.monotonic()-started)*1000,2)}

@app.post("/feedback")
def feedback(req:Feedback,authorization:str|None=Header(default=None)):
    authenticate(authorization)
    with lock:
        record=observations.pop(req.request_id,None)
        if record is None: raise HTTPException(404,"unknown or already scored request")
        get_router().update(*record,req.success)
    return {"accepted":True}
