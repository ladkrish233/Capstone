from fastapi import APIRouter, Header, HTTPException

from app.security import check_key
from app.tracker import current_facts, retract_facts

router=APIRouter()

@router.get("/facts")
async def list_facts(x_api_key:str|None=Header(default=None)):
    check_key(x_api_key,"API_KEY")
    return await current_facts()

@router.post("/facts/{fact_id}",status_code=204)
async def drop_facts(fact_id:int,x_api_key:str|None=Header(default=None)):
    check_key(x_api_key,"API_KEY")
    if not await retract_facts(fact_id):
        raise HTTPException(status_code=404, detail="Fact not found")