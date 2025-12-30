from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from datetime import datetime

class ProcessResult(BaseModel):
    entity_id: str = Field(..., description="ID of the item being evaluated")
    entity_name: Optional[str] = None
    passed: bool
    criteria_results: Dict[str, Any] 
    metrics: Dict[str, Any] = Field(default_factory=dict)


class XRayStep(BaseModel):
    run_id: str = Field(..., description="Links this step to a specific parent execution/trace")
    step_name: str = Field(..., description="Name of the step")
    timestamp: datetime = Field(default_factory=datetime.now,)
    
    inputs: Dict[str, Any] = Field(default_factory=dict, description="All the inputs at a given step")
    outputs: Dict[str, Any] = Field(default_factory=dict, description="All the outputs at a given step")
    reasoning: str = Field(..., description="High-level summary")
    process: List[ProcessResult] = Field(default_factory=list, description="Describes the details of various operations at a given step")

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}