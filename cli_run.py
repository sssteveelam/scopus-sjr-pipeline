import argparse
import pandas as pd
import sys
from scopus_analyzer import (
    generate_queries,
    search_scopus_api,
    fetch_pdf_links_parallel,
    match_sjr_data,
    score_and_rank
)

def main():
    parser = argparse.ArgumentParser(description="Scopus & SJR Research Pipeline")
    parser.add_argument("--api-key", required=True, help="Elsevier Scopus API Key")
    parser.add_argument("--inst-token", help="Elsevier Institutional Token (optional)")
    parser.add_argument("--sjr-csv", required=True, help="Path to SCImago SJR CSV file")
    parser.add_argument("--limit", type=int, default=50, help="Maximum number of papers to fetch per query")
    parser.add_argument("--email", default="researcher@example.com", help="Email for Unpaywall API")
    parser.add_argument("--output", default="ket_qua_nghien_cuu.xlsx", help="Output file path (.xlsx or .csv)")
    
    args = parser.parse_args()
    
    print("[-] Generating optimal Scopus search queries...")
    queries = generate_queries()
    
    all_papers = []
    seen_dois = set()
    seen_titles = set()
    
    for i, q in enumerate(queries, 1):
        print(f"[-] Running Query {i}/{len(queries)}: {q[:100]}...")
        papers = search_scopus_api(q, args.api_key, args.inst_token, args.limit)
        print(f"  -> Found {len(papers)} papers.")
        
        for p in papers:
            doi = p.get("doi", "").lower().strip()
            title = p.get("title", "").lower().strip()
            
            if doi and doi in seen_dois:
                continue
            if title and title in seen_titles:
                continue
                
            if doi:
                seen_dois.add(doi)
            if title:
                seen_titles.add(title)
                
            all_papers.append(p)
            
    print(f"[-] Total unique papers found: {len(all_papers)}")
    
    if not all_papers:
        print("[!] No results retrieved. Exiting.")
        sys.exit(0)
        
    all_papers = fetch_pdf_links_parallel(all_papers, args.email)
    
    print("[-] Matching with SCImago SJR Journal Quartiles (ISSN & Fuzzy)...")
    df = pd.DataFrame(all_papers)
    try:
        df = match_sjr_data(df, args.sjr_csv)
    except Exception as e:
        print(f"[!] Error during SJR matching: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
        
    print("[-] Calculating Domain Relevance Score...")
    df = score_and_rank(df)
    
    try:
        if args.output.endswith(".xlsx"):
            df.to_excel(args.output, index=False)
        else:
            df.to_csv(args.output, index=False)
        print(f"[+] SUCCESS: Results saved to {args.output}")
    except Exception as e:
        print(f"[!] Error saving file: {e}")
        fallback = "results_fallback.csv"
        df.to_csv(fallback, index=False)
        print(f"[+] Fallback: Saved to {fallback}")

if __name__ == "__main__":
    main()
