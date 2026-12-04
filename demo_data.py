#!/usr/bin/env python3
"""Adds demo animals with photos to a local AdoptDontShop stack, for walkthrough videos.

It works through the app's own API as the seeded rescue staff, the same way the app's `pnpm db:seed` does, so it
only ever runs against a stack that already has the dev personas. It is safe to run again: an animal that already
exists is left alone, apart from having its photo set.

The photos are downloaded into walkthroughs/photos/ and are not uploaded to the app: see PHOTO_PATH below.

    python demo_data.py walkthroughs/adoptdontshop-demo.json --api http://localhost:4000

Standard library only. See docs/walkthroughs.md.
"""
import argparse, http.cookiejar, json, os, re, sys, urllib.error, urllib.parse, urllib.request

# The app only shows photos from its own storage. The demo photos are not uploaded: each animal is given a path
# under this prefix, and walkthrough.py answers requests for it from walkthroughs/photos/ ("serve" in the config).
PHOTO_PATH = '/uploads/demo/'
PET_FIELDS = ('name', 'type', 'breed', 'gender', 'size', 'age_group', 'age_years', 'short_description', 'long_description')


class ApiError(Exception):
    pass


class Session:
    """One signed-in user: a cookie jar plus the CSRF token the API wants on every write."""

    def __init__(self, base, opener=None):
        self.base, self.csrf = base.rstrip('/'), None
        self.opener = opener or urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, body=None):
        headers, data = {'Accept': 'application/json'}, None
        if body is not None:
            data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        if method != 'GET':
            headers['x-csrf-token'] = self._csrf()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=60) as r:
                text = r.read().decode()
        except urllib.error.HTTPError as e:
            raise ApiError(f'{method} {path} failed: {e.code} {e.read().decode()[:300]}')
        except OSError as e:
            raise ApiError(f'{method} {path} failed: {e}')
        return json.loads(text) if text else None

    def _csrf(self):
        if not self.csrf:
            self.csrf = self.request('GET', '/api/v1/csrf-token')['csrfToken']
        return self.csrf

    def login(self, email, password):
        self.request('POST', '/api/v1/auth/login', {'email': email, 'password': password})
        return self


def photo_name(pet_name):
    return re.sub(r'[^a-z0-9]+', '-', pet_name.lower()).strip('-') + '.jpg'


def validate(data):
    """The list of animals in a demo file, or ApiError saying what is wrong with it."""
    pets = data.get('pets') if isinstance(data, dict) else None
    if not isinstance(pets, list) or not pets:
        raise ApiError('the demo file needs a "pets" list')
    seen = set()
    for p in pets:
        for key in ('name', 'rescue', 'staff'):
            if not p.get(key):
                raise ApiError(f'every animal needs "{key}"')
        if p['name'] in seen:
            raise ApiError(f'"{p["name"]}" is listed twice')
        seen.add(p['name'])
        if p.get('photo') and not p['photo'].startswith('https://'):
            raise ApiError(f'{p["name"]}: "photo" must be an https:// link')
    return pets


def create_body(pet, rescue_id):
    """What to send to create this animal, or None when the file only names an existing one."""
    if not pet.get('type'):
        return None
    return {**{k: pet[k] for k in PET_FIELDS if k in pet}, 'rescue_id': rescue_id}


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'social-generator'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def find_rescue(staff, name):
    found = staff.request('GET', f'/api/v1/rescues?search={urllib.parse.quote(name)}&limit=100')
    row = next((r for r in found.get('data') or [] if r['name'] == name), None)
    if row is None:
        raise ApiError(f'no rescue called "{name}". Run the app\'s own seed first (pnpm db:seed).')
    return row['rescue_id']


def seed(pets, api, photos, password, log=print, fetch=fetch, session=Session):
    sessions, rescue_ids, made = {}, {}, 0
    for pet in pets:
        staff = sessions.get(pet['staff']) or sessions.setdefault(pet['staff'], session(api).login(pet['staff'], password))
        rescue_id = rescue_ids.get(pet['rescue']) or rescue_ids.setdefault(pet['rescue'], find_rescue(staff, pet['rescue']))
        found = staff.request('GET', f'/api/v1/pets?rescueId={rescue_id}&search={urllib.parse.quote(pet["name"])}&status=all&limit=100')
        row = next((p for p in found.get('data') or [] if p['name'] == pet['name']), None)
        if row is None:
            body = create_body(pet, rescue_id)
            if body is None:
                raise ApiError(f'{pet["name"]} is not in {pet["rescue"]} yet, and the demo file has no details to create it')
            row, made = staff.request('POST', '/api/v1/pets', body)['data'], made + 1
        changes = {k: pet[k] for k in ('age_years', 'long_description') if k in pet and row.get(k) != pet[k]}
        if changes:
            staff.request('PATCH', f'/api/v1/pets/{row["pet_id"]}', changes)
        if pet.get('photo'):
            file_name = photo_name(pet['name'])
            target = os.path.join(photos, file_name)
            if not os.path.exists(target):
                os.makedirs(photos, exist_ok=True)
                with open(target, 'wb') as f:
                    f.write(fetch(pet['photo']))
            want = PHOTO_PATH + file_name
            have = [i['url'] for i in row.get('images') or []]
            for url in have:
                if url != want:
                    staff.request('DELETE', f'/api/v1/pets/{row["pet_id"]}/images?imageUrl={urllib.parse.quote(url, safe="")}')
            if want not in have:
                staff.request('POST', f'/api/v1/pets/{row["pet_id"]}/images', {'images': [want]})
        log(f'  {pet["name"]} ({pet["rescue"]})')
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description='Add demo animals with photos to a local AdoptDontShop stack.')
    ap.add_argument('config')
    ap.add_argument('--api', default='http://localhost:4000', help='the gateway of the local stack')
    ap.add_argument('--password', default=None, help='the dev persona password (default: $SEED_PASSWORD, then DevPassword123!)')
    a = ap.parse_args(argv)
    host = urllib.parse.urlparse(a.api).hostname
    if host not in ('localhost', '127.0.0.1'):
        print('demo_data.py only runs against a stack on this machine (localhost).', file=sys.stderr)
        return 2
    try:
        with open(a.config, encoding='utf-8') as f:
            pets = validate(json.load(f))
        made = seed(pets, a.api, os.path.join(os.path.dirname(os.path.abspath(a.config)), 'photos'), a.password or os.environ.get('SEED_PASSWORD') or 'DevPassword123!')
    except (ApiError, OSError, ValueError) as e:
        print(f'demo data failed: {e}', file=sys.stderr)
        return 1
    print(f'{len(pets)} animals ready ({made} new).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
