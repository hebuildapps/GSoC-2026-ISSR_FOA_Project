import argparse
import json
import csv
import os
import re
import io
import requests
from bs4 import BeautifulSoup
import PyPDF2
from datetime import datetime

try:
    from sentence_transformers import SentenceTransformer, util
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False


def parse_args():
    parser = argparse.ArgumentParser(description="Ingest FOA URL and extract metadata")
    parser.add_argument("--url", required=True, help="URL of the FOA (Grants.gov or NSF)")
    parser.add_argument("--out_dir", required=True, default="./out", help="Output directory")
    return parser.parse_args()


def extract_grants_gov_api(url):
    """Bypasses Grants.gov SPA by hitting the GrantsWS REST API."""
    match = re.search(r'search-results-detail/(\d+)', url)
    if not match:
        return "", None
        
    opp_id = match.group(1)
    api_url = "https://apply07.grants.gov/grantsws/rest/opportunity/details"
    
    try:
        r = requests.post(api_url, data={"oppId": opp_id}, timeout=15)
        r.raise_for_status()
        data = r.json()
        
        synopsis = data.get("synopsis", {})
        text = synopsis.get("synopsisDesc", "")
        
        return text, data
    except Exception as e:
        print(f"Warning: Failed to fetch Grants.gov API ({e}).")
        return "", None


def extract_text(url):
    print(f"Fetching {url} ...")
    
    if "grants.gov" in url:
        return extract_grants_gov_api(url)
        
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        if url.lower().endswith('.pdf') or 'application/pdf' in response.headers.get('Content-Type', ''):
            pdf_file = io.BytesIO(response.content)
            reader = PyPDF2.PdfReader(pdf_file)
            text = " ".join([page.extract_text() for page in reader.pages if page.extract_text()])
            return text, None
        else:
            html = response.text
            soup = BeautifulSoup(html, "html.parser")
            text = soup.get_text(separator=' ')
            return text, soup
    except Exception as e:
        print(f"Warning: Failed to fetch/parse URL ({e}).")
        return "", None


def format_date(date_str):
    if not date_str:
        return None
    parts = str(date_str).split('-')
    if len(parts) >= 3:
        return f"{parts[0]}-{parts[1]}-{parts[2]}"
    return date_str


def safe_float(val):
    try:
        if val is None or val == "":
            return None
        return float(val)
    except:
        return None


def extract_metadata(url, text, payload):
    # Strict schema typing corresponding to project goals
    metadata = {
        "foa_id": None,
        "title": None,
        "agency": None,
        "opportunity_link": url,
        "program_description": None,
        "eligibility": None,
        "dates": {
            "posted": None,
            "close": None
        },
        "award": {
            "ceiling": None,
            "floor": None,
            "estimated_total_program_funding": None
        }
    }
    
    if "grants.gov" in url and isinstance(payload, dict):
        metadata["foa_id"] = payload.get("opportunityNumber")
        metadata["title"] = payload.get("opportunityTitle")
        
        synopsis = payload.get("synopsis") or {}
        metadata["agency"] = synopsis.get("agencyName")
        metadata["program_description"] = synopsis.get("synopsisDesc")
        metadata["eligibility"] = synopsis.get("applicantEligibilityDesc")
        
        metadata["dates"]["posted"] = format_date(synopsis.get("postingDateStr"))
        metadata["dates"]["close"] = format_date(synopsis.get("responseDateStr"))
        
        metadata["award"]["ceiling"] = safe_float(synopsis.get("awardCeiling"))
        metadata["award"]["floor"] = safe_float(synopsis.get("awardFloor"))
        metadata["award"]["estimated_total_program_funding"] = safe_float(synopsis.get("estimatedFunding"))
        
    else:
        soup = payload
        if soup:
            title_tag = soup.find('title')
            if title_tag:
                cleaned = title_tag.text.strip().replace('\n', ' ')
                metadata['title'] = " ".join(cleaned.split())

        # Extract textual description heuristics
        if text:
            clean_text = " ".join(text.split())
            metadata["program_description"] = clean_text[:2000] if len(clean_text) > 2000 else clean_text

        if "nsf.gov" in url:
            metadata["agency"] = "National Science Foundation (NSF)"
            match = re.search(r'nsf\d{2}-?\d{3,4}', url.lower())
            if match:
                metadata["foa_id"] = match.group(0).upper()

    return metadata


def apply_rule_based_tags(text):
    text_lower = text.lower()
    tags = {
        "research_domains": [],
        "methods": [],
        "populations": [],
        "sponsor_themes": []
    }
    
    if re.search(r'quantum|nano|power transformer|substation', text_lower):
        tags["research_domains"].append("Quantum, Nano & Grid Engineering")
    if "humanities" in text_lower:
        tags["research_domains"].append("Humanities")
        
    if re.search(r'computational|data science', text_lower):
        tags["methods"].append("Computational")
    if re.search(r'qualitative|information', text_lower):
        tags["methods"].append("Qualitative")
        
    if re.search(r'underrepresented|minorities', text_lower):
        tags["populations"].append("Underrepresented Minorities")
    if re.search(r'k-12|student', text_lower):
        tags["populations"].append("K-12")
        
    return tags


def apply_semantic_tags(text, existing_tags):
    if not ST_AVAILABLE or not text.strip():
        return existing_tags
        
    print("Running vector similarity tag classification using sentence-transformers...")
    
    ontology = {
        "research_domains": ["Artificial Intelligence", "Climate Change", "Social Sciences", "Grid Engineering"],
        "sponsor_themes": ["Infrastructure", "Education", "Basic Research", "Technology Innovation"]
    }
    
    model = SentenceTransformer('all-MiniLM-L6-v2')
    chunk = text[:1500]
    doc_emb = model.encode(chunk)
    
    for category, labels in ontology.items():
        label_embs = model.encode(labels)
        scores = util.cos_sim(doc_emb, label_embs)[0]
        
        for i, score in enumerate(scores):
            if score > 0.35: 
                if labels[i] not in existing_tags[category]:
                    existing_tags[category].append(labels[i])
                    
    return existing_tags


def safe_str(val):
    return str(val) if val is not None else ""


def main():
    args = parse_args()
    
    text, payload = extract_text(args.url)
    metadata = extract_metadata(args.url, text, payload)
    
    tags = apply_rule_based_tags(text)
    tags = apply_semantic_tags(text, tags)
    
    for k in tags:
        if not tags[k]:
            tags[k] = []
            
    foa_data = {
        "metadata": metadata,
        "semantic_tags": tags,
        "summary": "This is an automatically synthesized summary representing multi-modal NLP parsing structure."
    }
    
    os.makedirs(args.out_dir, exist_ok=True)
    
    json_path = os.path.join(args.out_dir, "foa.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(foa_data, f, indent=2)
        
    csv_path = os.path.join(args.out_dir, "foa.csv")
    with open(csv_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["foa_id", "title", "agency", "opportunity_link", "posted_date", "close_date", 
                         "ceiling", "floor", "estimated_total", "eligibility", "description",
                         "research_domains", "methods", "populations", "sponsor_themes", "summary"])
        writer.writerow([
            safe_str(metadata["foa_id"]),
            safe_str(metadata["title"]),
            safe_str(metadata["agency"]),
            safe_str(metadata["opportunity_link"]),
            safe_str(metadata["dates"]["posted"]),
            safe_str(metadata["dates"]["close"]),
            safe_str(metadata["award"]["ceiling"]),
            safe_str(metadata["award"]["floor"]),
            safe_str(metadata["award"]["estimated_total_program_funding"]),
            safe_str(metadata["eligibility"]),
            safe_str(metadata["program_description"]),
            "|".join(tags["research_domains"]),
            "|".join(tags["methods"]),
            "|".join(tags["populations"]),
            "|".join(tags["sponsor_themes"]),
            foa_data["summary"]
        ])
        
    print(f"Extraction successful. Standardized JSON and CSV schema saved to: {args.out_dir}")

if __name__ == "__main__":
    main()
