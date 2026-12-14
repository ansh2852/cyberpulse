"""
A reality check for the 1 to 5 rating.

These are real headlines and criminal claims from 13 and 14 December 2026. Each one
has the rating a careful person gave it by hand. The rating rules should land close:
on average within half a point, and never more than 2 points away.

If you change rating.py, run this to see whether the change made things better or worse:
    pytest tests/test_rating_real_stories.py -s
"""
from app.rating import rate_attack

NEWS = [
 ("EVE Online data breach exposes players' real-world identities", 1, 2),
 ("Ryanair data breach at payment provider impacts 500,000 passengers", 1, 3),
 ("Czech government shuts down IT systems to contain cyberattack", 1, 4),
 ("Police seize Chaos ransomware sites, confirm link to BlackSuit", 1, 1),
 ("GitHub says hackers breached 4,300 internal repos in May incident", 1, 2),
 ("F5 warns of BIG-IP APM, AI security zero-days exploited in attacks", 1, 3),
 ("Hackers reportedly breach US Cyber Command, target Pentagon", 3, 4),
 ("AI-powered cyberattacks can be disrupted by Tetris, Breakout", 1, 1),
 ("Cyberattack on investment giant Principal bars millions from accessing retirement accounts", 4, 5),
 ("US Labor Department coordinating with states after cyberattacks on unemployment systems", 2, 4),
 ("Vulnerabilities in six countries' immigration systems allow broad access to passports", 2, 4),
 ("Woolworths takes $180m sales hit with worse to come after cyberattack", 9, 4),
 ("Woolworths cyberattack leaves supermarket shelves bare", 3, 4),
 ("Regional Australia Bank is investigating a cyber security incident and potential data breach", 1, 3),
 ("Origin Energy confirms customer data accessed by cyberattack on subsidiary 1Bill", 4, 3),
 ("Australia's Wesfarmers flags further customer data breach at Bunnings", 3, 3),
 ("Australians urged to have cyberattack plans in place", 1, 1),
 ("CISA failed to test cyber tools deployed to nearly 100 federal agencies, DHS watchdog says", 1, 1),
]
# (victim, group, country, sector, data size, description, expected)
CLAIMS = [
 ("Arthrex","Inception","US","Healthcare","731 GB","5,601 SSN-format values, production patient-linked rows", 3),
 ("Carvana Co.","Inception","US","Retail & E-Commerce","1.8 TB","~529,684,478 records includes unmasked EINs", 3),
 ("Druckerei Bloch AG","bravox","CH","Manufacturing",None,"Printing, Publishing and Professional Print Production Services.", 1),
 ("State of Alberta (Canada)","azur","CA","Government & Defense",None,"Status: waiting | Data size: 523GB State of Alberta wildfire data", 3),
 ("Donor Alliance","rhysida","US","Healthcare",None,"the organ and tissue procurement organization for Colorado", 2),
 ("marchofdimes.org","Scarlettgroup","US","Healthcare",None,"nonprofit dedicated to improving the health of mothers and babies", 2),
 ("Pizza Hut, LLC","Inception","US","Hospitality","79 GB","8 years of payroll records with bank account and routing numbers", 3),
 ("Tennsco","Wallstreet","US","Manufacturing",None,"For over 60 years, Tennsco has been a trusted leader in steel storage.", 1),
 ("City of Moraine","Shard","US","Government & Defense","254 GB","Moraine is a suburb of Dayton", 3),
 ("Fallon County Federal Credit Union","akira","US","Financial Services",None,"The O'Fallon Historical Museum is dedicated to preserving history", 2),
]


def distances():
    for title, sites, expected in NEWS:
        yield title, abs(rate_attack(title, reported_by=sites)["rating"] - expected)
    for victim, group, _country, sector, size, description, expected in CLAIMS:
        details = f"group: {group}. sector: {sector}. data size: {size or 'unknown'}. {description}"
        yield victim, abs(rate_attack(f"{victim} {details}", is_ransomware_claim=True)["rating"] - expected)


def test_rating_is_close_to_a_careful_person():
    results = list(distances())
    average = sum(d for _, d in results) / len(results)
    print(f"\naverage distance: {average:.2f} points over {len(results)} stories")
    for name, d in results:
        if d:
            print(f"  off by {d}: {name}")
    assert average <= 0.5
    assert max(d for _, d in results) <= 2
