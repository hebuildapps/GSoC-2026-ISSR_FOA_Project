# FOA Ingestion Script

A minimal Python script to ingest FOA URLs or PDFs (e.g., Grants.gov, NSF, or raw PDF forms) and extract fields into JSON and CSV while maintaining strict schema compliance.

## Project Vision & Planned Approach
This sprint represents a minimal viable script. The final production-ready **HumanAI** architecture will be structured via these comprehensive layers:
1. **Ingestion Layer:** Utilize `requests` / `BeautifulSoup` for HTML logic, scaling from `PyPDF2` to layout-aware computer vision extractors like `PyMuPDF` or `LayoutLM` for complex, multi-column government PDFs bridging missing datasets.
2. **Hybrid Semantic Layer:** Implement multi-tier semantic abstraction. 
   - **Deterministic Rules:** Regex mappings applied from declarative configuration (`repos.yaml`) for exact matches ("Ph.D." mapped to "Graduate Students").
   - **Embedding-Based Vector Similarity:** Utilize `sentence-transformers` (`all-MiniLM-L6-v2`) locally to vector format FOA summaries and compare via cosine similarity against global NIH/CASRAI research ontologies.
   - **LLM-Assisted Reasoning:** Integrating Gemini Flash as an advanced reasoning fallback to analyze latent properties (e.g., verifying if interdisciplinary STEM proposals inherently cover Humanities).
3. **Data Storage Framework:** Finalizing artifacts gracefully in JSON/CSV, while scaling robust production databases (FAISS / ChromaDB) and utilizing `Pydantic` self-healing model validation.

## Setup

```bash
pip install -r requirements.txt
```

*Note: The script will auto-download the `all-MiniLM-L6-v2` transformer model weights (~90MB) on the first execution to parse sentence-transformer vectors.*

## Usage

Execute the program providing the target URL (HTML OR PDF) alongside the output directory path:

```bash
python main.py --url "https://www.nsf.gov/funding/opportunities/nqni-national-quantum-nanotechnology-infrastructure/nsf26-505/solicitation" --out_dir ./out
```

### Outputs

The program maintains strict schema validation (never skipping fields; null values fall back iteratively to `"N/A"`) inside of the specified folder:
- `out/foa.json` (Structured semantic FOA document mapping)
- `out/foa.csv` (Tabular extraction layer for broader batch matching)
