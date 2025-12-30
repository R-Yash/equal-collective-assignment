# Equal Collective Assignment submission

### An X-Ray Module to add Tracing to your LLM Applications

A comprehensive system for tracing and visualizing multi-step pipeline executions. This project provides both execution tracing capabilities and an interactive dashboard for debugging and understanding pipeline behavior. 

## 🎯 Overview

X-Ray is a lightweight execution tracing system that captures:
- **Step-level information**: Inputs, outputs, and reasoning for each pipeline step
- **Entity-level details**: Individual items processed with pass/fail status and criteria results
- **Complete decision trails**: Full context for understanding why decisions were made

The system includes a Streamlit dashboard for visualizing traces, querying results, and debugging pipeline executions.

## 📋 Setup Instructions

### Prerequisites

- **Python 3.13+** 
- **Google Gemini API Key** (for LLM-based steps)
- **pip** (Package Manager) 

### Installation

1. **Clone or navigate to the project directory:**
   ```bash
   git clone https://github.com/R-Yash/equal-collective-assignment
   cd equal-collective-assignment
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up environment variables:**
   
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_api_key_here 
   ```

   You can get a Gemini API key from [Google AI Studio](https://makersuite.google.com/app/apikey).

### Running the Demo Application

1. **Run the competitor analysis pipeline:**
   ```bash
   python demo_app.py
   ```

   This will:
   - Execute the competitor analysis pipeline for a certain product. 
   - Generate trace files in the `xray_traces/` directory
   - Print execution details to the console

2. **Launch the dashboard:**
   ```bash
   streamlit run dashboard.py
   ```

   The dashboard will automatically open in your browser at `http://localhost:8501`

##  Approach

### Architecture

The system consists of three main components:

#### 1. **X-Ray Tracing System** (`xray.py`)

A lightweight recorder that captures execution traces:

- **Session-based tracing**: Use `recorder.session()` context manager to automatically start/end runs
- **Step recording**: Call `recorder.record_step()` to log:
  - Step name and timestamp
  - Inputs and outputs
  - Reasoning (LLM-generated explanations)
  - Process results (entity-level evaluations)
- **Automatic persistence**: Traces are saved as JSON files in `xray_traces/`

**Example usage:**
```python
from xray import recorder
from models import ProcessResult

with recorder.session():
    recorder.record_step(
        step_name="filter_products",
        inputs={"count": 100},
        outputs={"passed": 25},
        reasoning="Filtered products based on price and rating criteria",
        process_results=[
            ProcessResult(
                entity_id="123",
                entity_name="Product A",
                passed=True,
                criteria_results={"price": {"passed": True}},
                metrics={"price": 29.99, "rating": 4.5}
            )
        ]
    )
```

#### 2. **Competitor Analysis Pipeline** (`demo_app.py`)

A demonstration pipeline that finds competitor products:

1. **Keyword Generation**: Uses LLM to extract search keywords from product info
2. **Candidate Search**: Searches for products using generated keywords
3. **Filtering**: Applies business logic filters (price range, rating, identity check)
4. **Relevance Evaluation**: LLM verifies if candidates are valid competitors
5. **Ranking & Selection**: Scores and selects the best competitor

Each step is instrumented with X-Ray tracing to capture the complete decision trail.

#### 3. **Interactive Dashboard** (`dashboard.py`)

A Streamlit-based visualization tool that provides:

- **Execution Overview**: High-level metrics and funnel analysis
- **Step-by-Step Details**: Expandable cards showing inputs, outputs, and reasoning
- **Queryable Tables**: Filter and search through entity evaluations
- **Quick Queries**: Pre-built queries for common debugging scenarios
  - All failed entities
  - Price filter failures
  - Rating filter failures
  - Custom criteria-based queries

### Data Model

The system uses Pydantic models for type safety:

- **`XRayStep`**: Represents a single pipeline step with inputs, outputs, reasoning, and process results
- **`ProcessResult`**: Represents an individual entity evaluation with pass/fail status, criteria results, and metrics


## Limitations

1. The current recorder uses a singleton instance without context variables, making it unsafe for concurrent requests. 
2. Steps are stored in-memory until the run completes. Long-running pipelines with thousands of items may cause issues.
3. Traces are currently saved localally 

## 🚀 Future Improvements

1. Implement a scalable backend and a database.
2. Use contextvars to store the trace ID and state locally for each request context.
3. Move towards the use of dectorators to implment context manager, casuing less boilerplate code.
4. Imporve dashboard. Move from a simple streamlit interface to a more robust React frontend.

## 📁 Project Structure

```
XRAY/
├── xray.py              # Core tracing system
├── models.py            # Pydantic data models
├── demo_app.py          # Competitor analysis pipeline demo
├── dashboard.py         # Streamlit dashboard
├── requirements.txt     # Project dependencies
├── xray_traces/         # Generated trace files (JSON)
└── README.md           # This file
```

## 🔧 Configuration

### Environment Variables

- `GEMINI_API_KEY`: Required for LLM-based steps in the demo pipeline

### Trace Storage

Traces are stored in the `xray_traces/` directory by default. You can customize this by modifying the `storage_dir` parameter when initializing `XRayRecorder`.

## 📝 Example Trace Structure

```json
[
  {
    "run_id": "uuid-here",
    "step_name": "apply_filters",
    "timestamp": "2025-12-30T20:38:42.675230",
    "inputs": {
      "config": {"min_price": 2.75, "max_price": 10.98, "min_rating": 2.5},
      "input_count": 32
    },
    "outputs": {
      "passed_count": 10
    },
    "reasoning": "Filtered 32 candidates down to 10 based on price and rating criteria",
    "process": [
      {
        "entity_id": "4",
        "entity_name": "Product Name",
        "passed": false,
        "criteria_results": {
          "price_range": {
            "passed": false,
            "value": 12.99,
            "range": [2.75, 10.98],
            "reason": "$12.99 outside range [2.75, 10.98]"
          }
        },
        "metrics": {"price": 12.99, "rating": 4.36, "reviews": 3}
      }
    ]
  }
]
```
