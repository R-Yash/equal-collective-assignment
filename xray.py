import json
import os
import uuid
from typing import Any, Dict, List, Optional
from datetime import datetime
from contextlib import contextmanager
from models import XRayStep, ProcessResult

class XRayRecorder:
    def __init__(self, storage_dir: str = "xray_traces"):
        self.storage_dir = storage_dir
        self.current_run_id: Optional[str] = None
        self.steps: List[XRayStep] = []
        
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir)

    def start_run(self, run_id: Optional[str] = None) -> str:
        self.current_run_id = run_id or str(uuid.uuid4())
        self.steps = []
        print(f"Started Run ID: {self.current_run_id}")
        return self.current_run_id

    def record_step(
        self,
        step_name: str,
        reasoning: str,
        inputs: Dict[str, Any] = None,
        outputs: Dict[str, Any] = None,
        process_results: List[ProcessResult] = None
    ):
        if not self.current_run_id:
            print("No active run. Starting new run.")
            self.start_run()

        inputs = inputs or {}
        outputs = outputs or {}
        process_results = process_results or []

        try:
            step = XRayStep(
                run_id=self.current_run_id,
                step_name=step_name,
                inputs=inputs,
                outputs=outputs,
                reasoning=reasoning,
                process=process_results,
                timestamp=datetime.now()
            )
            self.steps.append(step)
        except Exception as e:
            print(f"Failed to record step '{step_name}': {e}")

    def end_run(self, filename: Optional[str] = None) -> str:
        if not self.current_run_id:
            print("No active run to save.")
            return ""

        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"run_{timestamp}_{self.current_run_id}.json"

        filepath = os.path.join(self.storage_dir, filename)

        try:
            data = [step.model_dump(mode='json') for step in self.steps]
            
            with open(filepath, "w", encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            print(f"X-Ray: Trace saved to {filepath}")
        except Exception as e:
            print(f"X-Ray Error: Failed to save trace to {filepath}: {e}")
            return ""
        finally:
            self.current_run_id = None
            self.steps = []
            
        return filepath

    @contextmanager
    def session(self, run_id: Optional[str] = None):
        self.start_run(run_id)
        try:
            yield self
        finally:
            self.end_run()

recorder = XRayRecorder()