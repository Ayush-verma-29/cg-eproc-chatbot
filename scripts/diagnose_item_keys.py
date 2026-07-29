import requests, json

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Referer': 'https://mkp.gem.gov.in/'
}

# 1. Tractor Operated Reaper
url1 = "https://mkp.gem.gov.in/farming-and-fishing-and-forestry-and-wildlife-machinery-and-accessories-agricultural-and-forestry-and-landscape-machinery-and-equipment-agricultural-machinery-for-harvesting-tractor-operated-reaper/search.json?sort_by=unit_listing_price&sort_order=asc&page=1"
r1 = requests.get(url1, headers=headers)
print("=== TRACTOR REAPER JSON ITEM ===")
if r1.status_code == 200:
    item = r1.json()['catalogs'][0]
    print(json.dumps(item, indent=2))

# 2. Ambulance
url2 = "https://mkp.gem.gov.in/ambulance-basic-life-support/search.json?sort_by=unit_listing_price&sort_order=asc&page=1"
r2 = requests.get(url2, headers=headers)
print("\n=== AMBULANCE JSON ITEM ===")
if r2.status_code == 200:
    item = r2.json()['catalogs'][0]
    print(json.dumps(item, indent=2))
