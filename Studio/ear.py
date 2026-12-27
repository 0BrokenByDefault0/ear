import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from engine import measure, predict


def clock(seconds):
    return f"{int(seconds)//60}:{int(seconds)%60:02}"


def card(track):
    bars = ''.join(f'<i title="{clock(i)} • {v} dBFS" style="height:{max(1,100+v*2)}%"></i>'
                   for i,v in enumerate(track['rms_dbfs']))
    bands = ''.join(f'<div>{k}<meter max="100" value="{v}"></meter>{v:.2f}%</div>'
                    for k,v in track['bands'].items())
    markers = ''.join(f'<span>{clock(m["second"])} &nbsp; {m["rms_change_db"]:+.1f} dB</span>'
                      for m in track['changes']) or 'No strong changes'
    return f"""<section><small>{clock(track['duration'])} &nbsp; / &nbsp; MEASURED</small>
    <h2>{escape(track['name'])}</h2><figure>{bars}</figure>
    <p>One-second RMS · left to right</p>
    <h3>Energy by frequency</h3>{bands}
    <h3>Stereo</h3>Side energy {track['side_percent']}% · L/R correlation {track['correlation'] if track['correlation'] is not None else 'unavailable'}
    <h3>Possible transitions</h3>{markers}
    <p>Compare the three seconds before and after each cue. Values show the level change.
    A tonal shift can trigger a cue even if the level stays steady.</p></section>"""


def report(data):
    body = ''.join(map(card, data['tracks']))
    for track,start,items in zip(data['tracks'], data.get('starts',[]), data.get('stems',[])):
        body += f"<section><small>SCNET / ESTIMATED SOURCES</small><h2>{escape(track['name'])} · {clock(start)}–{clock(start+10)}</h2>"
        for name, item in items.items():
            body += f"<h3>{escape(name.title())}</h3>{item['rms_dbfs']} dBFS RMS · {item['side_percent']}% side energy"
            if 'accents_seconds' in item:
                body += '<p>Drum accent candidates in seconds from start of song</p>' + ' · '.join(map(str,item['accents_seconds']))
        body += '<p>Separation can leak sound between sources. Drum peaks may combine several hits.</p></section>'
    if data.get('suggestions'):
        body += '<section><small>STEMFX / EXPERIMENTAL</small><h2>Source → reference</h2>'
        body += 'Ten seconds each, starting at ' + ' and '.join(map(clock,data['starts']))
        body += '<p>These are suggested transformations. Different performances and separation artifacts can mislead the model. Audition one change at a time at matched volume.</p>'
        for stem, chain in data['suggestions'].items():
            body += '<h3>'+escape(stem.title())+'</h3>'
            for fx in chain:
                body += '<b>'+escape(str(fx['effect']))+'</b> '+escape(json.dumps(fx.get('params',{})))+'<br>'
            if not chain:
                body += 'No suggestion'
        body += '</section>'
    if data.get('error'):
        body += '<section>StemFX unavailable • '+escape(data['error'])+'</section>'
    return """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
    <title>EAR Studio · Listening notes</title><style>
    body{margin:6vh auto;padding:0 5%;max-width:760px;background:#101514;color:#edf3ef;font:16px/1.55 system-ui;overflow-wrap:anywhere}
    small,b{color:#a4ebc3}h1{font-size:38px;letter-spacing:-2px}h2{margin:6px 0 20px}
    section{background:#19221f;border:1px solid #34453d;border-radius:16px;padding:5%;margin-bottom:22px}
    figure{display:flex;align-items:end;height:104px;gap:1px;margin:0}i{flex:1;background:#8cdeb3}
    p{color:#b0c0b7;font-size:14px}div{display:grid;grid-template-columns:35% 45% 20%;align-items:center}
    meter{width:90%;accent-color:#8cdeb3}span{display:inline-block;padding:5px 10px;background:#293a32;margin:3px;border-radius:6px}
    </style><small>EAR &nbsp; / &nbsp; STUDIO</small><h1>Listening notes</h1>""" + body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('reference', type=Path, nargs='?')
    parser.add_argument('--stems', action='store_true')
    parser.add_argument('--starts', nargs="+", type=int)
    parser.add_argument('--out', type=Path, default=Path.home()/'EAR Reports')
    args = parser.parse_args()
    paths = [args.source] + ([args.reference] if args.reference else [])
    data = dict(tracks=[measure(p) for p in paths])
    folder = args.out/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)

    def save():
        (folder/'analysis.json').write_text(json.dumps(data, indent=2, allow_nan=False))
        (folder/'report.html').write_text(report(data), encoding='utf-8')

    save()
    print(folder, flush=True)
    if args.reference or args.stems:
        data['starts'] = args.starts or [t['excerpt_start'] for t in data['tracks']]
        try:
            if len(data['starts']) != len(paths) or None in data['starts']:
                raise ValueError("Each track needs ten seconds and one start time.")
            data['stems'] = []
            data['suggestions'] = predict(paths, data['starts'], data['stems'])
        except Exception as exc:
            data['error'] = str(exc)
            print(exc, file=sys.stderr)
        save()
    if sys.platform == 'darwin':
        subprocess.run(['open', str(folder/'report.html')])
    return int('error' in data)


if __name__ == '__main__':
    sys.exit(main())
