import requests
import json
url = "https://apply07.grants.gov/grantsws/rest/opportunity/details"
r = requests.post(url, data={"oppId": "360465"})
with open("d:/GSoC_sub26/grants_dump.json", "w") as f:
    try:
        json.dump(r.json(), f, indent=2)
    except Exception as e:
        json.dump({"error": str(e), "status_code": r.status_code}, f)
