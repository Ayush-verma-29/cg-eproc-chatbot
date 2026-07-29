import requests, json

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Referer': 'https://mkp.gem.gov.in/'
}

url_auto = "https://mkp.gem.gov.in/browse_nodes/autocomplete?term=farm+tractor&product_search=true&browse_node=home"
r = requests.get(url_auto, headers=headers)
print("Autocomplete for 'farm tractor':")
print(json.dumps(r.json()[:3], indent=2))

node_url = r.json()[0]['browse_node_url']
print(f"\nNode URL: {node_url}")

r_search = requests.get(f"https://mkp.gem.gov.in/{node_url}/search.json?sort_by=unit_listing_price&sort_order=asc&page=1", headers=headers)
data = r_search.json()
catalogs = data.get("catalogs", [])
print(f"Total Results: {data.get('number_of_results')}")
if catalogs:
    print("\nFirst Item Payload:")
    first = catalogs[0]
    print(f"  Title: {first.get('title')}")
    print(f"  List Price: {first.get('list_price')}")
    print(f"  Final Price: {first.get('final_price')}")
    print(f"  is_buyable: {first.get('is_buyable')}")
    print(f"  is_l1: {first.get('is_l1')}")
