"""Inventory the authored co-op physics controls in the installed truck classes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat
import zipfile


def parse(raw):
    text = raw.decode("utf-8-sig")
    # The game dialect uses some colon-containing names without namespace declarations.
    # Expat's default literal-name mode preserves them without altering the source.
    builder = ET.TreeBuilder()
    parser = expat.ParserCreate()
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.Parse("<document>" + re.sub(r"<\?xml[^?]*\?>", "", text) + "</document>", True)
    return builder.close()


def summarize(root):
    models = root.findall("./Truck/PhysicsModel")
    return {
        "physics_models": len(models),
        "net_sync": [dict(n.attrib) for m in models for n in m.findall("NetSync")],
        "body_frames": [[b.get("ModelFrame"), b.get("NetSync")] for m in models for b in m.iter("Body")],
    }


def inspect(game):
    path = game/"preload/paks/client/initial.pak"
    sync_fields, body_modes, other_nodes = Counter(), Counter(), Counter()
    trucks = skipped = 0
    ck = None
    with zipfile.ZipFile(path) as stock:
        for member in stock.infolist():
            name = member.filename.replace("\\","/")
            if not re.search(r"/classes/trucks/[^/]+\.xml$",name):
                continue
            try:
                doc = parse(stock.read(member))
            except (expat.ExpatError, UnicodeError):
                skipped += 1
                continue
            if doc.find("Truck") is None:
                continue
            trucks += 1
            data = summarize(doc)
            for entry in data["net_sync"]:
                sync_fields.update(entry.keys())
            body_modes.update(mode for _, mode in data["body_frames"] if mode)
            for node in doc.find("Truck").iter():
                for symbol in [node.tag,*node.attrib]:
                    if re.search("net(work|sync|entity)|replicat|peerid|serverendpoint|remoteowner",symbol,re.I):
                        other_nodes[symbol] += 1
            if name == "[media]/classes/trucks/chevrolet_ck1500.xml":
                ck = data
    sample = summarize(parse((game/"Media/Mod Templates/mod_scout/classes/trucks/mod_scout.xml").read_bytes()))
    if not ck or not ck["body_frames"] or not sample["body_frames"] or not sync_fields:
        raise ValueError("Missing CK1500, sample mod or stock NetSync control")
    return dict(truck_documents=trucks, unparsed_documents=skipped, netsync_attribute_uses=sync_fields,
                explicit_body_modes=body_modes, network_named_fields=other_nodes, ck1500=ck, sample=sample)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    print(json.dumps(inspect(parser.parse_args().game),indent=2))
