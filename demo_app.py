import json
import os
from typing import Any, Dict, List
import requests
from google import genai
from dotenv import load_dotenv

from xray import recorder
from models import ProcessResult

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

def LLM_call(prompt: str, model: str = "gemini-2.5-flash") -> str:
    try:
        res = client.models.generate_content(model=model, contents=prompt)
        return res.text
    except Exception as e:
        print(f"LLM Error: {e}")
        return ""

def generate_step_reasoning(step_name: str, context: str) -> str:
    """
    Uses the LLM to generate a short, accurate explanation of *why* the step produced its result.
    """
    prompt = f"""
    You are an observation engine for a software pipeline. 
    Analyze the execution context for the step "{step_name}" and provide a 1-sentence reasoning summary.
    
    Context:
    {context}
    
    Output ONLY the reasoning sentence. No pre-amble.
    """
    return LLM_call(prompt).strip()

def get_data() -> List[Dict[str, Any]]:
    URL = "https://dummyjson.com/products?limit=0"
    response = requests.get(URL)
    return response.json()["products"]

def extract_keywords(product_data: Dict[str, Any]) -> List[str]:
    print(f"\n1) Generating keywords for {product_data.get('title')}")
    
    prompt = f"""
        Generate 4 relevant search keywords from the product title and category.
        Product: {product_data.get('title')} ({product_data.get('category')})
        Description: {product_data.get('description')}

        Return ONLY the keywords separated by commas. No intro text.
        Make sure that the keywords are all single worded.
        Example output: running, sneakers, athletic
    """
    response_text = LLM_call(prompt)
    
    keywords = [k.strip().lower() for k in response_text.split(",") if k.strip()]
    print(f"Generated: {keywords}\n")

    reasoning_context = f"Input Product: {product_data.get('title')}. Generated Keywords: {keywords}."
    recorder.record_step(
        step_name="keyword_generation",
        inputs={
            "product_title": product_data.get('title'), 
            "category": product_data.get('category'),
            "description_snippet": product_data.get('description')[:50] + "..." 
        },
        outputs={"keywords": keywords,"model": "gemini-2.5-flash"},
        reasoning=generate_step_reasoning("keyword_generation", reasoning_context)
    )

    return keywords

def search_candidates(keywords: List[str]) -> List[Dict[str, Any]]:
    print(f"2) Searching candidates via API")
    candidates = {}
    search_stats = []

    if not keywords:
        return []
    
    for keyword in keywords:
        url = f"https://dummyjson.com/products/search?q={keyword}&limit=30"
        
        try:
            response = requests.get(url)
            results = response.json().get('products', [])
            
            search_stats.append(f"'{keyword}': {len(results)} results")

            for item in results:
                candidates[item['id']] = item
                
            print(f"Found {len(results)} results for '{keyword}'")
        except Exception as e:
            print(f"API Error for keyword '{keyword}': {e}")
            search_stats.append(f"'{keyword}': Error {str(e)}")
            continue
    
    unique_candidates = list(candidates.values())
    print(f"Total unique candidates after deduplication: {len(candidates)}\n")

    reasoning_context = f"Keywords searched: {keywords}. Search results per keyword: {', '.join(search_stats)}. Total unique items found: {len(unique_candidates)}."
    recorder.record_step(
        step_name="search_candidates",
        inputs={"keywords": keywords},
        outputs={"total_found": len(unique_candidates), "search_breakdown": search_stats},
        reasoning=generate_step_reasoning("search_candidates", reasoning_context)
    )

    return unique_candidates

def apply_filters(candidates: List[Dict[str, Any]], ref_product: Dict[str, Any]) -> List[Dict[str, Any]]:
    print(f"3) Applying filters")
    
    passed_candidates = []
    process_results = [] 
    
    ref_price = ref_product.get('price', 0)
    min_price = ref_price * 0.5  
    max_price = ref_price * 2
    min_rating = 2.5             
    
    print(f"\ta) Price Range: 0.5x - 2x of reference (${min_price} - ${max_price})")
    print(f"\tb) Rating: minimum {min_rating}")
    fail_counts = {"price": 0, "rating": 0}

    for item in candidates:
        price = item.get('price', 0)
        rating = item.get('rating', 0)
        
        criteria_log = {}
        is_passed = True
        
        if not (min_price <= price <= max_price):
            is_passed = False
            fail_counts["price"] += 1
            criteria_log["price_range"] = {
                "passed": False,
                "value": price,
                "range": [min_price, max_price],
                "reason": f"${price} outside range [{min_price:.2f}, {max_price:.2f}]"
            }
        else:
            criteria_log["price_range"] = {
                "passed": True, 
                "value": price,
                "range": [min_price, max_price],
                "reason": f"${price} within range [{min_price:.2f}, {max_price:.2f}]"
            }

        if rating < min_rating:
            is_passed = False
            fail_counts["rating"] += 1
            criteria_log["min_rating"] = {
                "passed": False,
                "value": rating,
                "threshold": min_rating,
                "reason": f"{rating} stars < {min_rating} minimum"
            }
        else:
            criteria_log["min_rating"] = {
                "passed": True,
                "value": rating,
                "threshold": min_rating,
                "reason": f"{rating} stars >= {min_rating} minimum"
            }

        if item.get('title') == ref_product.get('title'):
            is_passed = False
            
        process_results.append(ProcessResult(
            entity_id=str(item.get('id')),
            entity_name=item.get('title'),
            passed=is_passed,
            metrics={"price": price, "rating": rating, "reviews": len(item.get('reviews', []))}, # Context preserved
            criteria_results=criteria_log
        ))

        if is_passed:
            passed_candidates.append(item)

    print(f"{len(passed_candidates)} candidates passed filters (out of {len(candidates)})\n")

    reasoning_context = (
        f"Input count: {len(candidates)}. Output count: {len(passed_candidates)}. "
        f"Failures: {fail_counts['price']} price, {fail_counts['rating']} rating"
    )
    
    recorder.record_step(
        step_name="apply_filters",
        inputs={
            "config": {"min_price": min_price, "max_price": max_price, "min_rating": min_rating},
            "reference_product_summary": {"title": ref_product.get('title'), "price": ref_price}, # Context
            "input_count": len(candidates)
        },
        outputs={"passed_count": len(passed_candidates)},
        process_results=process_results,
        reasoning=generate_step_reasoning("apply_filters", reasoning_context)
    )

    return passed_candidates

def evaluate_relevance(candidates: List[Dict[str, Any]], ref_product: Dict[str, Any]) -> List[Dict[str, Any]]:
    print(f"4) LLM evaluating relevance for {len(candidates)} items")
    
    verified_candidates = []
    process_results = []
    
    for item in candidates:
        prompt = f"""
        I am looking for a competitor product to: "{ref_product.get('title')}" (Category: {ref_product.get('category')}).
        
        Candidate: "{item.get('title')}" (Category: {item.get('category')}, Description: {item.get('description')})
        
        Is this candidate a valid alternative/competitor? 
        Answer "YES" or "NO", followed by a brief reasoning statement.
        """
        
        decision = LLM_call(prompt=prompt, model='gemini-2.5-flash').strip().upper()
        is_relevant = "YES" in decision
        
        process_results.append(ProcessResult(
            entity_id=str(item.get('id')),
            entity_name=item.get('title'),
            passed=is_relevant,
            criteria_results={
                "llm_judgment": {
                    "passed": is_relevant,
                    "response": decision,
                    
                }
            },
            metrics={"category": item.get('category')} # Context
        ))
        
        if is_relevant:
            verified_candidates.append(item)
    
    print(f"{len(verified_candidates)} confirmed as valid competitors")

    reasoning_context = (
        f"Evaluated {len(candidates)} items. {len(verified_candidates)} confirmed relevant. "
        f"Reference category: {ref_product.get('category')}."
    )
    
    recorder.record_step(
        step_name="evaluate_relevance",
        inputs={"input_count": len(candidates), "reference_category": ref_product.get('category')},
        outputs={"verified_count": len(verified_candidates),"model": "gemini-2.5-pro"},
        process_results=process_results,
        reasoning=generate_step_reasoning("evaluate_relevance", reasoning_context)
    )

    return verified_candidates

def rank_and_select(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    print(f"\n5) Ranking and selecting best match...")
    
    if not candidates:
        return None
        
    scored_items = []
    process_results = []
    
    for item in candidates:
        review_count = len(item.get('reviews', []))
        rating = item.get('rating', 0)
        
        score = rating + (review_count * 0.1)
        scored_items.append((score, item))
        
        process_results.append(ProcessResult(
            entity_id=str(item.get('id')),
            entity_name=item.get('title'),
            passed=True,
            criteria_results={"ranking_algorithm": {"score": score}},
            metrics={"score": score, "rating": rating, "review_count": review_count} # Context
        ))
    
    scored_items.sort(key=lambda x: x[0], reverse=True)
    
    best_match = scored_items[0][1]
    best_score = scored_items[0][0]
    print(f"Selected: {best_match.get('title')} (Score: {best_score:.2f})")

    reasoning_context = (
        f"Ranked {len(candidates)} candidates. Winner '{best_match.get('title')}' had highest score ({best_score:.2f}) "
        f"due to {len(best_match.get('reviews', []))} reviews and {best_match.get('rating')} rating."
    )
    
    recorder.record_step(
        step_name="rank_and_select",
        inputs={"candidate_count": len(candidates)},
        outputs={"winner": best_match.get('title'), "winner_score": best_score},
        process_results=process_results,
        reasoning=generate_step_reasoning("rank_and_select", reasoning_context)
    )

    return best_match

def run_competitor_pipeline():
    reference_product = get_data()[71]
    
    print(f"Reference Product: {reference_product['title']} ---")

    with recorder.session():
        keywords = extract_keywords(reference_product)
        raw_candidates = search_candidates(keywords)
        filtered_candidates = apply_filters(raw_candidates, reference_product)
        
        if not filtered_candidates:
            print("Pipeline stopped: No candidates passed filters.")
            return

        verified_candidates = evaluate_relevance(filtered_candidates, reference_product)
        
        if not verified_candidates:
            print("Pipeline stopped: No candidates passed LLM verification.")
            return

        winner = rank_and_select(verified_candidates)
        
        if winner:
            print(f"\nWINNER: {winner.get('title')} - ${winner.get('price')}")
            print(json.dumps(winner, indent=2))

if __name__ == "__main__":
    run_competitor_pipeline()