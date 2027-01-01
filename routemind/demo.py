"""Public, stateless, credential-free research dashboard. Never invokes providers."""
import json
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .workflow import Option, plan
from .optimizer import shadow_plan

ROOT=Path(__file__).resolve().parent.parent
DATA={name:json.loads((ROOT/"results"/file).read_text()) for name,file in
      {"migration":"v1_benchmark.json","release":"release_stress.json","published":"sprout_replay.json"}.items()}
app=FastAPI(title="RouteMind Research Lab",version="1.0.0")
app.mount("/assets",StaticFiles(directory=ROOT/"web"),name="assets")

@app.get("/")
def home():return FileResponse(ROOT/"web"/"index.html")
@app.get("/health")
def health():return {"status":"ok","version":"1.0.0","mode":"offline_research_demo","provider_calls":False}
@app.get("/api/benchmarks")
def benchmarks():return DATA
@app.get("/api/workflow")
def workflow(budget:float=Query(ge=0,le=20),latency:float=Query(ge=0,le=10000),risk:float=Query(ge=0,le=1)):
    options=[Option("Small",.4,180,.12),Option("Mid",1.2,380,.045),Option("Strong",3,850,.012)]
    try:return plan([("Extract",options),("Reason",options),("Validate",options)],budget,latency,risk)
    except ValueError as exc:raise HTTPException(422,str(exc))
@app.get("/api/shadow")
def shadow(budget:float=Query(ge=0,le=10),calls:int=Query(ge=0,le=16)):
    return shadow_plan([("reasoning","mid",.7,9),("math","small",.3,4),
                        ("code","small",.3,7),("general","small",.2,2)],budget,calls)
