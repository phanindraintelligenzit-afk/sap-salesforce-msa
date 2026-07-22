"""Notion page creator — search for workspace and create page."""
import os, json, requests

NOTION_API_KEY = os.environ.get("NOTION_API_KEY", "")
NOTION_API_URL = "https://api.notion.com/v1"
HEADERS = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28",
}

def search_all():
    """Search for all pages and databases."""
    resp = requests.post(
        f"{NOTION_API_URL}/search",
        headers=HEADERS,
        json={"page_size": 50},
    )
    if resp.status_code == 200:
        data = resp.json()
        results = data.get("results", [])
        print(f"Found {len(results)} items total")
        print(f"Has more: {data.get('has_more', False)}")
        for item in results[:20]:
            obj_type = item.get("object", "unknown")
            item_id = item.get("id", "")
            if obj_type == "database":
                title = item.get("title", [{}])[0].get("plain_text", "Untitled DB")
                print(f"  [DB] {title} ({item_id})")
            elif obj_type == "page":
                # Try to get page title
                props = item.get("properties", {})
                title = "Untitled Page"
                for key in props:
                    p = props[key]
                    if p.get("type") == "title":
                        titles = p.get("title", [])
                        if titles:
                            title = titles[0].get("plain_text", "Untitled")
                print(f"  [PAGE] {title} ({item_id})")
        return results
    print(f"Search error: {resp.status_code} {resp.text[:1000]}")
    return []

def create_page_in_db(database_id, title, description):
    """Create a page in a database."""
    payload = {
        "parent": {"database_id": database_id},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Status": {"select": {"name": "Active"}},
        },
        "children": [
            {"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": "SAP-Salesforce Managed Service Agent (SSMSA)"}}]}},
            {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": "Enterprise AI Agent for SAP-Salesforce Integration Managed Services"}}]}},
            {"object": "block", "type": "heading_3", "heading_3": {"rich_text": [{"type": "text", "text": {"content": "Overview"}}]}},
            {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": description}}]}},
            {"object": "block", "type": "heading_3", "heading_3": {"rich_text": [{"type": "text", "text": {"content": "Repository"}}]}},
            {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [
                {"type": "text", "text": {"content": "GitHub: "}},
                {"type": "text", "text": {"content": "phanindraintelligenzit-afk/sap-salesforce-msa", "link": {"url": "https://github.com/phanindraintelligenzit-afk/sap-salesforce-msa"}}},
            ]}},
            {"object": "block", "type": "heading_3", "heading_3": {"rich_text": [{"type": "text", "text": {"content": "Capabilities"}}]}},
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": "AI Ticket Triage — LLM-powered classification of SAP-Salesforce integration tickets"}}]}},
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": "Integration Health Monitor — Real-time polling of SAP CPI and Salesforce APIs"}}]}},
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": "Automated Remediation — Playbooks for credential rotation, IDOC reprocessing, message resubmission"}}]}},
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": "RAG Knowledge Base — Vector store for ticket resolution patterns"}}]}},
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": "Multi-channel Notifications — Slack, Email, Webhooks"}}]}},
        ],
    }

    resp = requests.post(f"{NOTION_API_URL}/pages", headers=HEADERS, json=payload)
    if resp.status_code == 200:
        data = resp.json()
        print(f"SUCCESS: Page created at {data.get('url')}")
        return data
    print(f"ERROR: {resp.status_code} {resp.text[:1000]}")
    return None

if __name__ == "__main__":
    if not NOTION_API_KEY:
        print("ERROR: NOTION_API_KEY not set")
        exit(1)

    results = search_all()

    # Find databases
    databases = [r for r in results if r.get("object") == "database"]
    pages = [r for r in results if r.get("object") == "page"]

    if databases:
        db = databases[0]
        db_id = db["id"]
        db_name = db.get("title", [{}])[0].get("plain_text", "Unnamed")
        print(f"\nUsing database: '{db_name}' ({db_id})")
        desc = (
            "The SAP-Salesforce Managed Service Agent (SSMSA) is an enterprise-grade AI agent "
            "that automates ticket triage, incident response, health monitoring, and knowledge management "
            "for complex SAP-Salesforce integration landscapes. Built for MSPs and enterprise IT teams, "
            "it uses LLM-powered classification to categorize integration tickets, polls SAP CPI and "
            "Salesforce APIs for real-time health monitoring, and executes automated remediation playbooks "
            "for common issues like credential expiry, IDOC failures, and rate limit breaches."
        )
        result = create_page_in_db(db_id, "SAP-Salesforce MSA (SSMSA)", desc)
        if result:
            print(f"\nDone! Page URL: {result.get('url')}")
    else:
        print("\nNo databases found. Creating a page under the workspace root...")
        desc = "Enterprise AI Agent for SAP-Salesforce Integration Managed Services."
        payload = {
            "parent": {"type": "workspace"},
            "properties": {
                "title": {"title": [{"text": {"content": "SAP-Salesforce MSA (SSMSA)"}}]},
            },
            "children": [
                {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": desc}}]}},
            ],
        }
        resp = requests.post(f"{NOTION_API_URL}/pages", headers=HEADERS, json=payload)
        if resp.status_code == 200:
            print(f"SUCCESS: Page created at {resp.json().get('url')}")
        else:
            print(f"ERROR: {resp.status_code} {resp.text[:1000]}")