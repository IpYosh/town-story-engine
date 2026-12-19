"""List ElevenLabs premade voices (id, name, labels) using the key in keys.env. Never prints the key."""
import json, sys, urllib.request
sys.path.insert(0, ".")
import settings
key = settings.key("ELEVENLABS_API_KEY")
if not key:
    print("NO KEY"); sys.exit(1)
req = urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key})
data = json.loads(urllib.request.urlopen(req, timeout=60).read())
for v in data.get("voices", []):
    lab = v.get("labels") or {}
    print("%s | %s | %s | %s | %s | %s" % (v["voice_id"], v["name"], lab.get("gender",""), lab.get("age",""), lab.get("use_case",""), lab.get("descriptive","")))
print("TOTAL", len(data.get("voices", [])))