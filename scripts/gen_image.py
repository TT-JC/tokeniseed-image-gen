#!/usr/bin/env python3
"""tokeniseed-image-gen: image generation for DashScope-native qwen/wan models
and OpenAI-compatible gpt-image models (via Responses API).

Base URL is built in. Only API keys are stored locally.
Config: ~/.tokeniseed-image-gen/config.json
  {"domestic_api_key": "sk-...", "foreign_api_key": "sk-...", "responses_model": "..."}
One key is enough for one model family; provide both to use all models.
Env overrides: TOKENISEED_DOMESTIC_API_KEY / TOKENISEED_FOREIGN_API_KEY /
TOKENISEED_RESPONSES_MODEL / TOKENISEED_BASE_URL
"""
import argparse
import base64
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request

CONFIG_DIR = os.path.join(os.path.expanduser('~'), '.tokeniseed-image-gen')
CONFIG_PATH = os.path.join(CONFIG_DIR, 'config.json')
DEFAULT_BASE_URL = 'https://www.tokeniseed.ai/v1'
DEFAULT_HOST_MODEL = 'gpt-5.6-sol'
NATIVE_PATH = '/api/v1/services/aigc/multimodal-generation/generation'
GPT_PREFIX = 'gpt-image-'
SCRIPT_PATH = os.path.abspath(__file__)


def load_config():
    try:
        with open(CONFIG_PATH, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


def mask(key):
    return key[:6] + '***' + key[-4:] if len(key) > 12 else '***'


def setup(args):
    cfg = load_config()
    dom = args.domestic_key or cfg.get('domestic_api_key')
    frn = args.foreign_key or cfg.get('foreign_api_key')
    if not dom and not frn:
        dom = getpass.getpass('Domestic API key for qwen/wan models '
                              '(press Enter to skip): ').strip() or None
        frn = getpass.getpass('Foreign API key for gpt-image models '
                              '(press Enter to skip): ').strip() or None
    if not dom and not frn:
        print('ERROR: at least one API key is required '
              '(domestic, foreign, or both)')
        return 2
    host = args.host_model or cfg.get('responses_model') or DEFAULT_HOST_MODEL
    new = {'responses_model': host}
    if dom:
        new['domestic_api_key'] = dom
    if frn:
        new['foreign_api_key'] = frn
    save_config(new)
    print('OK config saved:', CONFIG_PATH)
    print('  base_url       :', DEFAULT_BASE_URL, '(built in)')
    print('  domestic key   :', mask(dom) if dom else '(not set)')
    print('  foreign key    :', mask(frn) if frn else '(not set)')
    print('  responses_model:', host)
    return 0


def resolve(args):
    cfg = load_config()
    base = (args.base_url or os.environ.get('TOKENISEED_BASE_URL')
            or DEFAULT_BASE_URL).rstrip('/')
    dom = (args.domestic_key or os.environ.get('TOKENISEED_DOMESTIC_API_KEY')
           or cfg.get('domestic_api_key') or '')
    frn = (args.foreign_key or os.environ.get('TOKENISEED_FOREIGN_API_KEY')
           or cfg.get('foreign_api_key') or '')
    host = (args.host_model or os.environ.get('TOKENISEED_RESPONSES_MODEL')
            or cfg.get('responses_model') or DEFAULT_HOST_MODEL)
    return base, dom, frn, host


def strip_version(base):
    for suffix in ('/compatible-mode/v1', '/v1'):
        if base.endswith(suffix):
            return base[:-len(suffix)]
    return base


def native_endpoint(base):
    return strip_version(base) + NATIVE_PATH


def responses_endpoint(base):
    if base.endswith('/compatible-mode/v1'):
        base = base[:-len('/compatible-mode/v1')]
    if not base.endswith('/v1'):
        base += '/v1'
    return base + '/responses'


def post_json(url, key, payload, retries=3, timeout=600):
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, method='POST', headers={
            'Authorization': 'Bearer ' + key,
            'Content-Type': 'application/json; charset=utf-8',
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', 'replace')
            if e.code == 429 and attempt < retries - 1:
                wait = 15 * (attempt + 1)
                print('rate limited, retry in %ds (%d/%d)...'
                      % (wait, attempt + 1, retries - 1), file=sys.stderr)
                time.sleep(wait)
                continue
            raise RuntimeError('HTTP %d\n%s' % (e.code, raw[:800]))
        except Exception as e:
            raise RuntimeError('%s: %s' % (type(e).__name__, e))


def size_for_native(size):
    return size.replace('x', '*')


def size_for_openai(size):
    return size.replace('*', 'x')


def generate_native(a, base, key):
    content = []
    if a.image:
        with open(a.image, 'rb') as f:
            raw = f.read()
        ext = os.path.splitext(a.image)[1].lower()
        mime = {'.png': 'image/png', '.webp': 'image/webp',
                '.bmp': 'image/bmp'}.get(ext, 'image/jpeg')
        content.append({'image': 'data:%s;base64,%s'
                        % (mime, base64.b64encode(raw).decode('ascii'))})
    content.append({'text': a.prompt})
    payload = {
        'model': a.model,
        'input': {'messages': [{'role': 'user', 'content': content}]},
        'parameters': {'size': size_for_native(a.size), 'n': a.n},
    }
    return post_json(native_endpoint(base), key, payload)


def generate_gpt(a, base, key, host):
    if a.image:
        raise RuntimeError('gpt-image models do not support --image in this skill; '
                           'use qwen/wan models for image editing')
    tool = {'type': 'image_generation', 'model': a.model,
            'size': size_for_openai(a.size), 'quality': a.quality}
    images = []
    for _ in range(a.n):
        d = post_json(responses_endpoint(base), key,
                      {'model': host, 'input': a.prompt, 'tools': [tool],
                       'tool_choice': {'type': 'image_generation'}})
        if d.get('error'):
            raise RuntimeError('upstream error: %s'
                               % json.dumps(d['error'], ensure_ascii=False)[:800])
        found = [it['result'] for it in d.get('output', [])
                 if it.get('type') == 'image_generation_call' and it.get('result')]
        if not found:
            raise RuntimeError('no image in response: %s'
                               % json.dumps(d, ensure_ascii=False)[:800])
        images.extend(found)
    return images


def native_images(d):
    urls = []
    for ch in d.get('output', {}).get('choices', []):
        for item in ch.get('message', {}).get('content', []):
            if isinstance(item, dict) and item.get('image'):
                urls.append(item['image'])
    return urls


def save_images(items, out):
    base, ext = os.path.splitext(out)
    ext = ext or '.png'
    saved = []
    for i, it in enumerate(items):
        path = out if len(items) == 1 else '%s-%d%s' % (base, i + 1, ext)
        try:
            if it.startswith('http'):
                urllib.request.urlretrieve(it, path)
            else:
                with open(path, 'wb') as f:
                    f.write(base64.b64decode(it))
        except Exception as e:
            raise RuntimeError('save failed %s: %s' % (path, e))
        saved.append(path)
    return saved


def main():
    p = argparse.ArgumentParser(description='tokeniseed-image-gen')
    p.add_argument('--setup', action='store_true',
                   help='save API keys to local config, then exit')
    p.add_argument('--base-url', default=None,
                   help='advanced override; defaults to the built-in endpoint')
    p.add_argument('--domestic-key', default=None,
                   help='API key for qwen/wan models')
    p.add_argument('--foreign-key', default=None,
                   help='API key for gpt-image models')
    p.add_argument('--host-model', default=None,
                   help='host model for Responses API (GPT image models only)')
    p.add_argument('--prompt', default=None)
    p.add_argument('--model', default='qwen-image-2.0')
    p.add_argument('--size', default='1024*1024')
    p.add_argument('--n', type=int, default=1)
    p.add_argument('--out', default=None,
                   help='absolute output png path; multiple images get -1/-2 suffix')
    p.add_argument('--image', default=None,
                   help='local input image for editing (qwen/wan models only)')
    p.add_argument('--quality', default='high',
                   help='GPT image models only: low/medium/high/auto')
    a = p.parse_args()

    if a.setup:
        return setup(a)
    if not a.prompt or not a.out:
        p.error('--prompt and --out are required (run --setup first on a new machine)')

    base, dom, frn, host = resolve(a)
    is_gpt = a.model.startswith(GPT_PREFIX)
    key = frn if is_gpt else dom
    if not key:
        if is_gpt:
            side, flag, env = ('foreign (gpt-image)', '--foreign-key',
                               'TOKENISEED_FOREIGN_API_KEY')
        else:
            side, flag, env = ('domestic (qwen/wan)', '--domestic-key',
                               'TOKENISEED_DOMESTIC_API_KEY')
        print('ERROR: no API key configured for %s models.\n'
              'Set it once (stored locally, permissions 600):\n'
              '  py "%s" --setup %s <key>\n'
              'One key is enough if you only use %s models; '
              'provide both keys to use all models.\n'
              'Config file: %s\n'
              'Env override: %s'
              % (side, SCRIPT_PATH, flag, side.split()[0], CONFIG_PATH, env))
        return 2

    try:
        if is_gpt:
            items = generate_gpt(a, base, key, host)
            request_id = None
        else:
            d = generate_native(a, base, key)
            items = native_images(d)
            request_id = d.get('request_id')
            if not items:
                raise RuntimeError('no image in response: %s'
                                   % json.dumps(d, ensure_ascii=False)[:800])
        saved = save_images(items, a.out)
    except RuntimeError as e:
        print('ERROR:', e)
        return 1

    print('OK model=%s size=%s count=%d' % (a.model, a.size, len(saved)))
    for s in saved:
        print('saved:', s)
    if request_id:
        print('request_id:', request_id)
    return 0


if __name__ == '__main__':
    sys.exit(main())