import json
import os
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import streamlit as st
import pandas as pd
import warnings
warnings.filterwarnings('ignore')

st.set_page_config(
    page_title="X-Ray",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

TRACES_DIR = "xray_traces"

def load_trace_files() -> List[Dict[str, Any]]:
    traces = []
    if not os.path.exists(TRACES_DIR):
        return traces
    
    for file in sorted(Path(TRACES_DIR).glob("run_*.json"), reverse=True):
        try:
            with open(file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if data and len(data) > 0:
                    first_step = data[0]
                    traces.append({
                        "filename": file.name,
                        "run_id": first_step.get("run_id", "unknown"),
                        "timestamp": first_step.get("timestamp", ""),
                        "step_count": len(data),
                        "data": data
                    })
        except Exception as e:
            st.error(f"Error loading {file.name}: {e}")
    
    return traces

def format_timestamp(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except:
        return ts

def extract_reference_product(steps: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    product_info = {}
    
    for step in steps:
        if step.get("step_name") == "keyword_generation":
            inputs = step.get("inputs", {})
            product_info = {
                "title": inputs.get("product_title", "Unknown"),
                "category": inputs.get("category", "Unknown"),
            }
            break
    
    for step in steps:
        if step.get("step_name") == "apply_filters":
            ref_summary = step.get("inputs", {}).get("reference_product_summary", {})
            if ref_summary:
                product_info.update({
                    "title": ref_summary.get("title", product_info.get("title", "Unknown")),
                    "price": ref_summary.get("price", None)
                })
            
            config = step.get("inputs", {}).get("config", {})
            if config and product_info.get("price"):
                product_info["filter_ranges"] = {
                    "min_price": config.get("min_price"),
                    "max_price": config.get("max_price"),
                    "min_rating": config.get("min_rating")
                }
            break
    
    return product_info if product_info else None

def get_step_summary(step: Dict[str, Any]) -> Dict[str, Any]:
    step_name = step.get("step_name", "unknown")
    inputs = step.get("inputs", {})
    outputs = step.get("outputs", {})
    process = step.get("process", [])
    
    summary = {
        "step_name": step_name,
        "timestamp": step.get("timestamp", ""),
        "reasoning": step.get("reasoning", ""),
        "inputs": inputs,
        "outputs": outputs,
        "process_count": len(process),
        "passed_count": sum(1 for p in process if p.get("passed", False)),
        "failed_count": sum(1 for p in process if not p.get("passed", True)),
        "process_results": process
    }
    
    return summary

def render_step_card(step_summary: Dict[str, Any], step_idx: int, total_steps: int):
    step_name = step_summary["step_name"]
    is_last = step_idx == total_steps - 1
    
    connector = "└──" if is_last else "├──"
    step_title = f"{connector} Step {step_idx + 1}: {step_name.replace('_', ' ').title()}"
    
    with st.expander(step_title, expanded=(step_idx == 0 or step_summary["failed_count"] > 0)):
        if step_summary["process_count"] > 0:
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Entities Processed", step_summary["process_count"])
            with col2:
                st.metric("Passed", step_summary["passed_count"], 
                         delta=f"{(step_summary['passed_count']/step_summary['process_count']*100):.1f}%" if step_summary["process_count"] > 0 else None)
            with col3:
                st.metric("Failed", step_summary["failed_count"],
                         delta=f"{(step_summary['failed_count']/step_summary['process_count']*100):.1f}%" if step_summary["process_count"] > 0 else None)
            with col4:
                pass_rate = (step_summary["passed_count"] / step_summary["process_count"] * 100) if step_summary["process_count"] > 0 else 0
                st.metric("Pass Rate", f"{pass_rate:.1f}%")
        
        if step_summary["reasoning"]:
            st.info(f"💭 **Reasoning:** {step_summary['reasoning']}")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if step_summary["inputs"]:
                st.markdown("**📥 Inputs:**")
                inputs_formatted = {}
                for key, value in step_summary["inputs"].items():
                    if isinstance(value, dict):
                        inputs_formatted[key] = value
                    elif isinstance(value, list) and len(value) > 5:
                        inputs_formatted[key] = f"{len(value)} items: {value[:3]} ..."
                    else:
                        inputs_formatted[key] = value
                st.json(inputs_formatted)
        
        with col2:
            if step_summary["outputs"]:
                st.markdown("**📤 Outputs:**")
                st.json(step_summary["outputs"])
        
        if step_summary["process_results"]:
            st.markdown("**🔍 Candidates Evaluated:**")
            render_process_results_table(step_summary["process_results"], step_name)
    
    if not is_last:
        st.markdown("")

def render_process_results_table(process_results: List[Dict[str, Any]], step_name: str):
    if not process_results:
        return
    
    rows = []
    for pr in process_results:
        row = {
            "Entity ID": pr.get("entity_id", ""),
            "Entity Name": pr.get("entity_name", ""),
            "Status": "✓ PASSED" if pr.get("passed", False) else "✗ FAILED",
            "Passed": pr.get("passed", False)
        }
        
        metrics = pr.get("metrics", {})
        for key, value in metrics.items():
            formatted_key = key.replace("_", " ").title()
            row[formatted_key] = value
        
        criteria = pr.get("criteria_results", {})
        failure_reasons = []
        for crit_name, crit_data in criteria.items():
            if isinstance(crit_data, dict):
                if not crit_data.get("passed", True):
                    reason = crit_data.get("reason", f"{crit_name} check failed")
                    failure_reasons.append(reason)
                formatted_crit = crit_name.replace("_", " ").title()
                if "value" in crit_data:
                    row[f"{formatted_crit} Value"] = crit_data["value"]
                if "threshold" in crit_data:
                    row[f"{formatted_crit} Threshold"] = crit_data["threshold"]
                if "range" in crit_data:
                    range_val = crit_data["range"]
                    if isinstance(range_val, list) and len(range_val) == 2:
                        row[f"{formatted_crit} Range"] = f"${range_val[0]:.2f} - ${range_val[1]:.2f}"
        
        row["Reasoning"] = "; ".join(failure_reasons) if failure_reasons else "N/A"
        rows.append(row)
    
    df = pd.DataFrame(rows)
    
    with st.expander("🔍 Filter & Query", expanded=False):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            status_filter = st.selectbox(
                "Status",
                ["All", "Passed Only", "Failed Only"],
                key=f"status_{step_name}"
            )
        
        with col2:
            numeric_cols = [c for c in df.columns if df[c].dtype in ['float64', 'int64'] and c not in ['Passed']]
            if numeric_cols:
                filter_col = st.selectbox("Filter by Metric", ["None"] + numeric_cols, key=f"metric_{step_name}")
            else:
                filter_col = None
        
        with col3:
            if filter_col and filter_col != "None":
                min_val = float(df[filter_col].min())
                max_val = float(df[filter_col].max())
                filter_range = st.slider(
                    f"{filter_col} Range",
                    min_val, max_val,
                    (min_val, max_val),
                    key=f"range_{step_name}"
                )
            else:
                filter_range = None
    
    filtered_df = df.copy()
    
    if status_filter == "Passed Only":
        filtered_df = filtered_df[filtered_df["Passed"] == True]
    elif status_filter == "Failed Only":
        filtered_df = filtered_df[filtered_df["Passed"] == False]
    
    if filter_col and filter_col != "None" and filter_range:
        filtered_df = filtered_df[
            (filtered_df[filter_col] >= filter_range[0]) &
            (filtered_df[filter_col] <= filter_range[1])
        ]
    
    if len(filtered_df) > 0:
        display_cols = ["Status", "Entity Name"]
        
        priority_metrics = ["Price", "Rating", "Reviews", "Review Count", "Score"]
        for metric in priority_metrics:
            if metric in filtered_df.columns:
                display_cols.append(metric)
        
        for col in sorted(df.columns):
            if col not in display_cols and col not in ["Status", "Entity Name", "Entity ID", "Passed", "Failure Reasons"]:
                display_cols.append(col)
        
        if "Failure Reasons" in filtered_df.columns:
            display_cols.append("Failure Reasons")
        
        display_cols = [c for c in display_cols if c in filtered_df.columns]
        
        display_df = filtered_df[display_cols].copy()
        
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True
        )
        
        passed_count = len(filtered_df[filtered_df["Passed"] == True])
        failed_count = len(filtered_df[filtered_df["Passed"] == False])
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Shown", len(filtered_df))
        with col2:
            st.metric("Passed", passed_count, delta=None)
        with col3:
            st.metric("Failed", failed_count, delta=None)
    else:
        st.warning("No entities match the selected filters.")

def render_execution_overview(steps: List[Dict[str, Any]]):
    st.header("📊 Execution Overview")
    
    col1, col2, col3, col4 = st.columns(4)
    
    total_entities = sum(len(step.get("process", [])) for step in steps)
    total_passed = sum(
        sum(1 for p in step.get("process", []) if p.get("passed", False))
        for step in steps
    )
    total_failed = total_entities - total_passed
    
    with col1:
        st.metric("Total Steps", len(steps))
    with col2:
        st.metric("Total Entities Evaluated", total_entities)
    with col3:
        st.metric("Total Passed", total_passed)
    with col4:
        st.metric("Total Failed", total_failed)
    
    st.subheader("Pipeline Flow")
    step_names = [step.get("step_name", "unknown").replace("_", " ").title() for step in steps]
    flow_text = " → ".join(step_names)
    st.markdown(f"**{flow_text}**")
    
    st.subheader("Funnel Analysis")
    funnel_data = []
    for step in steps:
        process = step.get("process", [])
        if process:
            passed = sum(1 for p in process if p.get("passed", False))
            failed = len(process) - passed
            pass_rate = (passed/len(process)*100) if process else 0
            funnel_data.append({
                "Step": step.get("step_name", "unknown").replace("_", " ").title(),
                "Input": len(process),
                "Passed": passed,
                "Failed": failed,
                "Pass Rate": f"{pass_rate:.1f}%"
            })
    
    if funnel_data:
        funnel_df = pd.DataFrame(funnel_data)

        for idx, row in funnel_df.iterrows():
            step_name = row["Step"]
            total = row["Input"]
            passed = row["Passed"]
            failed = row["Failed"]
            
            if total > 0:
                pass_pct = (passed / total) * 100
                
                st.markdown(f"**{step_name}**")
                col1, col2, col3 = st.columns([4, 1, 1])
                with col1:
                    if passed > 0:
                        st.progress(pass_pct / 100, text=f"✓ {passed} passed")
                    if failed > 0:
                        st.progress((failed / total), text=f"✗ {failed} failed")
                with col2:
                    st.metric("Total", total)
                with col3:
                    st.metric("Pass Rate", f"{pass_pct:.1f}%")
                st.markdown("")
        
        st.dataframe(funnel_df, use_container_width=True, hide_index=True)

def render_product_header(product_info: Dict[str, Any]):
    st.markdown("---")
    
    st.markdown(f"### 🛍️ Reference Product: **{product_info.get('title', 'Unknown')}**")
    
    col1, col2, col3 = st.columns([2, 2, 2])
    
    with col1:
        st.markdown("**Product Details**")
        if product_info.get("category"):
            st.markdown(f"📂 **Category:** `{product_info['category']}`")
        if product_info.get("price") is not None:
            st.markdown(f"💰 **Price:** `${product_info['price']:.2f}`")
                
    with col2:
        st.markdown("**Filter Criteria**")
        filter_ranges = product_info.get("filter_ranges", {})
        if filter_ranges:
            if filter_ranges.get("min_price") and filter_ranges.get("max_price"):
                st.markdown(f"💵 **Price Range:** `${filter_ranges['min_price']:.2f} - ${filter_ranges['max_price']:.2f}`")
            if filter_ranges.get("min_rating"):
                st.markdown(f"⭐ **Min Rating:** `{filter_ranges['min_rating']:.1f}★`")
        else:
            st.caption("No filter criteria available")
    
    with col3:
        st.markdown("**Execution Info**")
        st.caption(f"🆔 Run ID: `{product_info.get('run_id', 'N/A')[:8]}...`")
        st.caption(f"🕐 {format_timestamp(product_info.get('timestamp', ''))}")
    
    st.markdown("---")

def main():
    st.title(" Competitor Analysis Dashboard")    
    traces = load_trace_files()
    
    if not traces:
        st.warning(f"No trace files found in {TRACES_DIR}. Run your pipeline to generate traces.")
        return
    
    st.sidebar.header("Select Execution")
    
    trace_options = {
        f"{format_timestamp(t['timestamp'])} ({t['step_count']} steps)": i
        for i, t in enumerate(traces)
    }
    
    selected_label = st.sidebar.selectbox(
        "Choose a trace file:",
        options=list(trace_options.keys()),
        index=0
    )
    
    selected_idx = trace_options[selected_label]
    selected_trace = traces[selected_idx]
    
    st.sidebar.markdown("---")
    st.sidebar.markdown("**Trace Info:**")
    st.sidebar.text(f"Run ID: {selected_trace['run_id'][:8]}...")
    st.sidebar.text(f"Steps: {selected_trace['step_count']}")
    st.sidebar.text(f"File: {selected_trace['filename']}")
    
    steps = selected_trace["data"]
    
    product_info = extract_reference_product(steps)
    if product_info:
        product_info["run_id"] = selected_trace['run_id']
        product_info["timestamp"] = selected_trace['timestamp']
        render_product_header(product_info)
    
    tab1, tab2 = st.tabs(["📊 Overview", "🔬 Detailed Steps"])
    
    with tab1:
        render_execution_overview(steps)
    
    with tab2:
        st.header("Step-by-Step Execution Trail")
        
        step_names = [s.get("step_name", "unknown") for s in steps]
        selected_step_name = st.selectbox(
            "Jump to Step:",
            options=step_names,
            format_func=lambda x: x.replace("_", " ").title()
        )
        
        selected_step_idx = step_names.index(selected_step_name)
        
        show_all = st.checkbox("Show All Steps", value=True)
        
        if show_all:
            for idx, step in enumerate(steps):
                step_summary = get_step_summary(step)
                render_step_card(step_summary, idx, len(steps))
        else:
            step = steps[selected_step_idx]
            step_summary = get_step_summary(step)
            render_step_card(step_summary, selected_step_idx, len(steps))
        
        st.markdown("---")
        st.subheader("🔎 Quick Queries")
        
        query_tab1, query_tab2, query_tab3, query_tab4 = st.tabs([
            "All Failed", "Price Failures", "Rating Failures", "Custom Query"
        ])
        
        with query_tab1:
            all_failed = []
            for step in steps:
                for pr in step.get("process", []):
                    if not pr.get("passed", True):
                        failure_reasons = []
                        for crit_data in pr.get("criteria_results", {}).values():
                            if isinstance(crit_data, dict) and not crit_data.get("passed", True):
                                reason = crit_data.get("reason", "Check failed")
                                failure_reasons.append(reason)
                        
                        all_failed.append({
                            "Step": step.get("step_name", "unknown").replace("_", " ").title(),
                            "Entity": pr.get("entity_name", ""),
                            "ID": pr.get("entity_id", ""),
                            "Reasons": "; ".join(failure_reasons) if failure_reasons else "N/A",
                            "Metrics": str(pr.get("metrics", {}))
                        })
            
            if all_failed:
                failed_df = pd.DataFrame(all_failed)
                st.dataframe(failed_df, use_container_width=True, hide_index=True)
                st.caption(f"Found {len(all_failed)} failed entities across all steps")
            else:
                st.success("✅ No failed entities found - all passed!")
        
        with query_tab2:
            price_failures = []
            for step in steps:
                if step.get("step_name") == "apply_filters":
                    for pr in step.get("process", []):
                        criteria = pr.get("criteria_results", {})
                        price_check = criteria.get("price_range", {})
                        if isinstance(price_check, dict) and not price_check.get("passed", True):
                            price_failures.append({
                                "Entity": pr.get("entity_name", ""),
                                "Price": f"${price_check.get('value', 0):.2f}",
                                "Range": f"${price_check.get('range', [0, 0])[0]:.2f} - ${price_check.get('range', [0, 0])[1]:.2f}",
                                "Reason": price_check.get("reason", "Price outside range")
                            })
            
            if price_failures:
                st.dataframe(pd.DataFrame(price_failures), use_container_width=True, hide_index=True)
                st.caption(f"Found {len(price_failures)} entities that failed price filter")
            else:
                st.info("No price filter failures found.")
        
        with query_tab3:
            rating_failures = []
            for step in steps:
                if step.get("step_name") == "apply_filters":
                    for pr in step.get("process", []):
                        criteria = pr.get("criteria_results", {})
                        rating_check = criteria.get("min_rating", {})
                        if isinstance(rating_check, dict) and not rating_check.get("passed", True):
                            rating_failures.append({
                                "Entity": pr.get("entity_name", ""),
                                "Rating": f"{rating_check.get('value', 0):.2f}★",
                                "Threshold": f"{rating_check.get('threshold', 0):.2f}★",
                                "Reason": rating_check.get("reason", "Rating below threshold")
                            })
            
            if rating_failures:
                st.dataframe(pd.DataFrame(rating_failures), use_container_width=True, hide_index=True)
                st.caption(f"Found {len(rating_failures)} entities that failed rating filter")
            else:
                st.info("No rating filter failures found.")
        
        with query_tab4:
            st.markdown("**Query by Step and Criteria**")
            
            step_options = [s.get("step_name", "unknown") for s in steps if s.get("process")]
            selected_query_step = st.selectbox("Select Step:", step_options, format_func=lambda x: x.replace("_", " ").title())
            
            if selected_query_step:
                selected_step_data = next(s for s in steps if s.get("step_name") == selected_query_step)
                process_results = selected_step_data.get("process", [])
                
                if process_results:
                    all_criteria = set()
                    for pr in process_results:
                        all_criteria.update(pr.get("criteria_results", {}).keys())
                    
                    if all_criteria:
                        selected_criteria = st.selectbox("Filter by Criteria:", ["All"] + sorted(all_criteria))
                        
                        if selected_criteria != "All":
                            filtered_results = []
                            for pr in process_results:
                                crit_data = pr.get("criteria_results", {}).get(selected_criteria, {})
                                if isinstance(crit_data, dict) and not crit_data.get("passed", True):
                                    filtered_results.append({
                                        "Entity": pr.get("entity_name", ""),
                                        "Status": "Failed",
                                        "Value": crit_data.get("value", "N/A"),
                                        "Threshold": crit_data.get("threshold", "N/A"),
                                        "Reason": crit_data.get("reason", "N/A")
                                    })
                            
                            if filtered_results:
                                st.dataframe(pd.DataFrame(filtered_results), use_container_width=True, hide_index=True)
                            else:
                                st.info(f"No entities failed the {selected_criteria} criteria.")
                        else:
                            st.info("Select a specific criteria to filter.")
                else:
                    st.info("This step has no process results to query.")

if __name__ == "__main__":
    main()

