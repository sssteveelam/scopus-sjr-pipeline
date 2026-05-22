import requests
import pandas as pd
import concurrent.futures
import re
from rapidfuzz import process, fuzz

def generate_queries():
    ai_terms = ["artificial intelligence", "AI", "algorithm", "algorithmic system"]
    liab_terms = ["liability", "civil liability", "strict liability", "legal responsibility"]
    dep_terms = ["deployer", "operator", "user organization", "high-risk AI", "EU AI Act"]
    
    # Group queries
    q1 = f"TITLE-ABS-KEY(({' OR '.join([f'\"{x}\"' for x in ai_terms])}) AND ({' OR '.join([f'\"{x}\"' for x in liab_terms])}) AND ({' OR '.join([f'\"{x}\"' for x in dep_terms])}))"
    q2 = f"TITLE-ABS-KEY(\"strict liability\" AND ({' OR '.join([f'\"{x}\"' for x in ai_terms])} OR {' OR '.join([f'\"{x}\"' for x in dep_terms])}))"
    q3 = f"TITLE-ABS-KEY(\"EU AI Act\" AND ({' OR '.join([f'\"{x}\"' for x in dep_terms])} OR {' OR '.join([f'\"{x}\"' for x in liab_terms])}))"
    
    return [q1, q2, q3]

def extract_paper_metadata(entry):
    title = entry.get("dc:title", entry.get("title", ""))
    journal = entry.get("prism:publicationName", entry.get("publicationName", ""))
    issn = entry.get("prism:issn", entry.get("issn", ""))
    eissn = entry.get("prism:eIssn", entry.get("eIssn", ""))
    cover_date = entry.get("prism:coverDate", entry.get("coverDate", ""))
    doi = entry.get("prism:doi", entry.get("doi", ""))
    citations = entry.get("citedby-count", entry.get("citations", "0"))
    abstract = entry.get("dc:description", entry.get("abstract", ""))
    
    try:
        citations = int(citations)
    except:
        citations = 0
        
    return {
        "title": str(title).strip(),
        "journal": str(journal).strip(),
        "issn": str(issn).strip(),
        "eissn": str(eissn).strip(),
        "coverDate": str(cover_date).strip(),
        "doi": str(doi).strip(),
        "citations": citations,
        "abstract": str(abstract).strip()
    }

def search_scopus_api(query, api_key, inst_token=None, limit=50):
    url = "https://api.elsevier.com/content/search/scopus"
    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json"
    }
    if inst_token:
        headers["X-ELS-Insttoken"] = inst_token
        
    results = []
    start = 0
    count_per_request = 25 # Standard Access limit is 25 per request
    
    while start < limit:
        current_count = min(count_per_request, limit - start)
        params = {
            "query": query,
            "count": current_count,
            "start": start,
            "view": "STANDARD"
        }
        
        try:
            response = requests.get(url, headers=headers, params=params, timeout=15)
            if response.status_code == 400:
                raise Exception(f"Scopus API error 400: {response.text}")
            elif response.status_code != 200:
                raise Exception(f"Scopus API error {response.status_code}: {response.text}")
                
            data = response.json()
            search_results = data.get("search-results", {})
            entries = search_results.get("entry", [])
            
            if not entries:
                break
                
            if isinstance(entries, dict):
                entries = [entries]
                
            for entry in entries:
                if "error" in entry:
                    continue
                results.append(extract_paper_metadata(entry))
                
            total_results = int(search_results.get("opensearch:totalResults", 0))
            if start + len(entries) >= total_results:
                break
                
            start += len(entries)
            
        except Exception as e:
            print(f"  [!] Error fetching at start={start}: {e}")
            break
            
    return results

def fetch_pdf_links_parallel(papers, email="researcher@example.com"):
    def fetch_single_pdf(paper):
        doi = paper.get("doi", "").strip()
        paper["pdf_link"] = ""
        paper["access_status"] = "Closed"
        
        if not doi:
            return paper
            
        url = f"https://api.unpaywall.org/v2/{doi}?email={email}"
        try:
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                is_oa = data.get("is_oa", False)
                if is_oa:
                    paper["access_status"] = "Open Access"
                    best_oa = data.get("best_oa_location", {})
                    if best_oa:
                        paper["pdf_link"] = best_oa.get("url_for_pdf", best_oa.get("url", ""))
                    else:
                        locations = data.get("oa_locations", [])
                        if locations:
                            paper["pdf_link"] = locations[0].get("url_for_pdf", locations[0].get("url", ""))
        except Exception:
            pass
        return paper
        
    updated_papers = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_single_pdf, p): p for p in papers}
        for future in concurrent.futures.as_completed(futures):
            updated_papers.append(future.result())
            
    return updated_papers

def load_sjr_csv(sjr_path):
    try:
        with open(sjr_path, 'r', encoding='utf-8', errors='ignore') as f:
            first_line = f.readline()
        delim = ';' if ';' in first_line else ','
        
        df_sjr = pd.read_csv(
            sjr_path,
            sep=delim,
            encoding='utf-8',
            on_bad_lines='skip',
            dtype=str
        )
    except Exception as e:
        df_sjr = pd.read_csv(sjr_path, sep=None, engine='python', on_bad_lines='skip', dtype=str)
    
    df_sjr.columns = [c.strip().replace('"', '').replace("'", "") for c in df_sjr.columns]
    
    col_map = {}
    for col in df_sjr.columns:
        col_lower = col.lower()
        if 'issn' in col_lower:
            col_map[col] = 'Issn'
        elif 'sjr' == col_lower:
            col_map[col] = 'SJR'
        elif 'quartile' in col_lower or 'best quartile' in col_lower:
            col_map[col] = 'SJR Best Quartile'
        elif 'title' in col_lower or 'source title' in col_lower:
            col_map[col] = 'Title'
        elif 'categories' in col_lower:
            col_map[col] = 'Categories'
            
    df_sjr = df_sjr.rename(columns=col_map)
    
    for required in ['Issn', 'SJR', 'SJR Best Quartile', 'Title', 'Categories']:
        if required not in df_sjr.columns:
            df_sjr[required] = ""
            
    def parse_issns(issn_str):
        if not isinstance(issn_str, str):
            return []
        parts = issn_str.replace('-', '').replace(' ', '').replace('"', '').replace("'", "").split(',')
        return [p.strip() for p in parts if p.strip()]
        
    df_sjr['issn_list'] = df_sjr['Issn'].apply(parse_issns)
    
    def clean_sjr_score(val):
        if not isinstance(val, str):
            if pd.isna(val): return 0.0
            return float(val)
        val_clean = val.replace(',', '.').replace(' ', '').strip()
        try:
            return float(val_clean)
        except ValueError:
            return 0.0
            
    df_sjr['SJR_float'] = df_sjr['SJR'].apply(clean_sjr_score)
    
    return df_sjr

def match_sjr_data(df, sjr_path):
    sjr_df = load_sjr_csv(sjr_path)
    
    # Initialize columns with safe default types (avoids LossySetitemError!)
    df["sjr_score"] = 0.0
    df["quartile"] = "Unranked"
    df["categories"] = ""
    df["matched_journal"] = ""
    df["match_method"] = "None"
    
    issn_lookup = {}
    for idx, row in sjr_df.iterrows():
        for issn in row['issn_list']:
            if issn:
                issn_lookup[issn] = {
                    "score": float(row["SJR_float"]),
                    "quartile": str(row["SJR Best Quartile"]).strip() if row["SJR Best Quartile"] else "Unranked",
                    "categories": str(row["Categories"]).strip() if row["Categories"] else "",
                    "journal": str(row["Title"]).strip()
                }
                
    sjr_journals = sjr_df['Title'].dropna().unique()
    sjr_title_lookup = {}
    for idx, row in sjr_df.iterrows():
        title = str(row["Title"]).strip()
        if title:
            sjr_title_lookup[title.lower()] = {
                "score": float(row["SJR_float"]),
                "quartile": str(row["SJR Best Quartile"]).strip() if row["SJR Best Quartile"] else "Unranked",
                "categories": str(row["Categories"]).strip() if row["Categories"] else "",
                "journal": title
            }
            
    for idx, row in df.iterrows():
        paper_issn = str(row.get("issn", "")).replace("-", "").replace(" ", "").strip()
        paper_eissn = str(row.get("eissn", "")).replace("-", "").replace(" ", "").strip()
        paper_journal = str(row.get("journal", "")).strip()
        
        matched = False
        
        if paper_issn and paper_issn in issn_lookup:
            m = issn_lookup[paper_issn]
            df.at[idx, "sjr_score"] = float(m["score"])
            df.at[idx, "quartile"] = m["quartile"] if m["quartile"] and m["quartile"] != "nan" else "Unranked"
            df.at[idx, "categories"] = m["categories"]
            df.at[idx, "matched_journal"] = m["journal"]
            df.at[idx, "match_method"] = "ISSN"
            matched = True
        elif paper_eissn and paper_eissn in issn_lookup:
            m = issn_lookup[paper_eissn]
            df.at[idx, "sjr_score"] = float(m["score"])
            df.at[idx, "quartile"] = m["quartile"] if m["quartile"] and m["quartile"] != "nan" else "Unranked"
            df.at[idx, "categories"] = m["categories"]
            df.at[idx, "matched_journal"] = m["journal"]
            df.at[idx, "match_method"] = "E-ISSN"
            matched = True
        elif paper_journal and paper_journal.lower() in sjr_title_lookup:
            m = sjr_title_lookup[paper_journal.lower()]
            df.at[idx, "sjr_score"] = float(m["score"])
            df.at[idx, "quartile"] = m["quartile"] if m["quartile"] and m["quartile"] != "nan" else "Unranked"
            df.at[idx, "categories"] = m["categories"]
            df.at[idx, "matched_journal"] = m["journal"]
            df.at[idx, "match_method"] = "Exact Title"
            matched = True
        elif paper_journal:
            best_match = process.extractOne(
                paper_journal, 
                sjr_journals, 
                scorer=fuzz.WRatio
            )
            if best_match and best_match[1] >= 85.0:
                matched_title = best_match[0]
                m = sjr_title_lookup[matched_title.lower()]
                df.at[idx, "sjr_score"] = float(m["score"])
                df.at[idx, "quartile"] = m["quartile"] if m["quartile"] and m["quartile"] != "nan" else "Unranked"
                df.at[idx, "categories"] = m["categories"]
                df.at[idx, "matched_journal"] = m["journal"]
                df.at[idx, "match_method"] = f"Fuzzy Title ({int(best_match[1])}%)"
                matched = True
                
        if not matched:
            df.at[idx, "sjr_score"] = 0.0
            df.at[idx, "quartile"] = "Unranked"
            df.at[idx, "categories"] = ""
            df.at[idx, "matched_journal"] = ""
            df.at[idx, "match_method"] = "None"
            
    def clean_quartile(q):
        q_str = str(q).strip().upper()
        for pq in ["Q1", "Q2", "Q3", "Q4"]:
            if pq in q_str:
                return pq
        return "Unranked"
        
    df["quartile"] = df["quartile"].apply(clean_quartile)
    return df

def score_and_rank(df):
    ai_terms = ["artificial intelligence", "ai", "algorithm", "algorithmic system", "autonomous system", "machine learning"]
    liability_terms = ["liability", "civil liability", "strict liability", "legal responsibility", "tort", "accountability", "fault"]
    deployer_terms = ["deployer", "operator", "user organization", "high-risk ai", "eu ai act", "ai act", "provider"]
    
    relevance_scores = []
    
    for idx, row in df.iterrows():
        title = str(row.get("title", "")).lower()
        abstract = str(row.get("abstract", "")).lower()
        
        ai_score = sum(title.count(term) * 3 + abstract.count(term) for term in ai_terms)
        liab_score = sum(title.count(term) * 3 + abstract.count(term) for term in liability_terms)
        dep_score = sum(title.count(term) * 3 + abstract.count(term) for term in deployer_terms)
        
        ai_present = any(term in title or term in abstract for term in ai_terms)
        liab_present = any(term in title or term in abstract for term in liability_terms)
        dep_present = any(term in title or term in abstract for term in deployer_terms)
        
        coverage_bonus = 0
        if ai_present: coverage_bonus += 5
        if liab_present: coverage_bonus += 5
        if dep_present: coverage_bonus += 5
        
        bonus = 0
        if "strict liability" in title or "strict liability" in abstract:
            bonus += 5
        if "eu ai act" in title or "eu ai act" in abstract:
            bonus += 5
        if "deployer" in title or "deployer" in abstract:
            bonus += 5
            
        total_score = ai_score + liab_score + dep_score + coverage_bonus + bonus
        relevance_scores.append(total_score)
        
    df["relevance_score"] = relevance_scores
    df = df.sort_values(by="relevance_score", ascending=False).reset_index(drop=True)
    return df
