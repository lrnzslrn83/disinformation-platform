"""Esegue il notebook in un kernel con la rete bloccata. Usarlo SOLO su una copia della seduta.

    eseguire_notebook.py notebooks/fact_checking_senato.ipynb --session <copia>
"""
from pathlib import Path
import json, re, sys, argparse
from jupyter_client.manager import start_new_kernel
p = argparse.ArgumentParser()
p.add_argument('notebook'); p.add_argument('--session', required=True)
p.add_argument('--set', action='append', default=[]); p.add_argument('--last', type=int, default=99)
p.add_argument('--show', default='')
a = p.parse_args()
cells = json.load(open(a.notebook, encoding='utf-8'))['cells']
km, kc = start_new_kernel(kernel_name='python3', cwd=str(Path(__file__).resolve().parents[5]))
show = {int(x) for x in a.show.split(',') if x}
try:
    seen = []
    guard = chr(10).join(open(sys.path[0] + '/' + name, encoding='utf-8').read() for name in ('nonet.py', 'netcheck.py'))
    kc.execute_interactive(guard, output_hook=lambda m: seen.append(m['content'].get('text', '')) if m['msg_type'] == 'stream' else None, timeout=60)
    print('controllo nel kernel:', ''.join(seen).strip())
    assert 'RETE BLOCCATA' in ''.join(seen)
    for i, c in enumerate(cells[:a.last + 1]):
        if c['cell_type'] != 'code': continue
        src = ''.join(c['source'])
        if i == 0:
            settings = [f'SESSION_DIRECTORY = Path(r"{a.session}")', *a.set]
            for line in settings:
                name = line.split('=')[0].strip()
                src, n = re.subn(rf'^{name} = .*$', lambda m: line, src, flags=re.M)
                assert n == 1, name
        out = []
        def hook(msg):
            t, d = msg['msg_type'], msg['content']
            if t == 'stream': out.append(d['text'])
            elif t == 'execute_result': out.append(d['data']['text/plain'])
            elif t == 'error': out.append(d['ename'] + ': ' + d['evalue'][:600] + '\n' + re.sub(r'\x1b\[[0-9;]*m', '', '\n'.join(d['traceback'][-3:]))[-1500:])
        reply = kc.execute_interactive(src, output_hook=hook, timeout=900)
        status = reply['content']['status']
        if i in show or status != 'ok':
            print(f'--- cell {i} [{status}]'); print(''.join(out)[:3500])
        if status != 'ok': sys.exit(1)
    print('ALL CELLS OK')
finally:
    kc.stop_channels(); km.shutdown_kernel(now=True)
