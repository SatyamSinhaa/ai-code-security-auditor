import json
import os
import structlog
from datetime import datetime

logger = structlog.get_logger()

class Reporter:
    def __init__(self, reports_dir: str = None):
        if reports_dir is None:
            # Env var override (used by Docker); fall back to <project>/analyzer/reports/
            default = os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports")
            reports_dir = os.getenv("REPORTS_DIR", default)
        self.reports_dir = reports_dir
        os.makedirs(self.reports_dir, exist_ok=True)

    def generate_report(self, task_id: str, repo_url: str, results: dict):
        report_data = {
            "task_id": task_id,
            "repo_url": repo_url,
            "timestamp": datetime.utcnow().isoformat(),
            "results": results
        }
        
        # Save as JSON
        json_path = os.path.join(self.reports_dir, f"report_{task_id}.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
            
        # Save as Markdown
        md_path = os.path.join(self.reports_dir, f"report_{task_id}.md")
        md_content = self._generate_markdown(report_data)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
            
        logger.info("report generated", task_id=task_id, json_path=json_path, md_path=md_path)

    def _generate_markdown(self, report_data: dict) -> str:
        md = f"# Security Audit Report: {report_data['repo_url']}\n\n"
        md += f"**Task ID:** {report_data['task_id']}\n"
        md += f"**Date:** {report_data['timestamp']}\n\n"
        
        results = report_data.get("results", {})
        
        for file_path, issues in results.items():
            md += f"## File: `{file_path}`\n\n"
            
            vulns = issues.get("vulnerabilities", [])
            if vulns:
                md += "### 🚨 Vulnerabilities\n"
                for v in vulns:
                    md += f"- **{v.get('severity', 'Unknown')}** | {v.get('category', 'General')}\n"
                    md += f"  - **Line:** {v.get('line_range', 'N/A')}\n"
                    md += f"  - **Description:** {v.get('description', '')}\n"
                    md += f"  - **Recommendation:** {v.get('recommendation', '')}\n"
                md += "\n"
                
            bugs = issues.get("bugs", [])
            if bugs:
                md += "### 🐛 Bugs\n"
                for b in bugs:
                    md += f"- **{b.get('type', 'General')} Bug** at {b.get('location', 'N/A')}\n"
                    md += f"  - **Description:** {b.get('description', '')}\n"
                    md += f"  - **Fix Suggestion:** {b.get('fix_suggestion', '')}\n"
                md += "\n"
                
            opts = issues.get("optimizations", [])
            if opts:
                md += "### ⚡ Optimizations\n"
                for o in opts:
                    md += f"- **{o.get('type', 'General')}** at {o.get('location', 'N/A')}\n"
                    md += f"  - **Description:** {o.get('description', '')}\n"
                md += "\n"
                
            if not vulns and not bugs and not opts:
                md += "*No issues found in this file.*\n\n"
                
        return md
