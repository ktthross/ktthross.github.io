"""Turn the collected year-end lists (lists_<year>.json, made by scrape_all.py) into the
summary numbers the site charts: writes ../_data/year_end_stats.json.

Run from this folder: python3 analyze.py
"""
import collections, datetime, glob, json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
LAST_FULL = 2025  # 2026's lists are still being published; leave it out of the odds
WINDOW = 5        # years of follow-up used for "comes back" odds

lists = [l for f in sorted(glob.glob(os.path.join(HERE, 'lists_*.json')))
         for l in json.load(open(f, encoding='utf-8')) if l['items']]
years = sorted({l['year'] for l in lists})
full = [y for y in years if y <= LAST_FULL]
n_lists = collections.Counter(l['year'] for l in lists)

album_lists = collections.defaultdict(collections.Counter)   # year -> album -> lists it is on
artist_lists = collections.defaultdict(collections.Counter)  # year -> artist -> lists they are on
entries = []                                                 # (year, album, rank or None)
spots = []                                                   # (year, album, rank or None, publication)
artist_albums = collections.defaultdict(collections.Counter) # (year, artist) -> album -> lists it is on
album_name, artist_name = {}, collections.defaultdict(collections.Counter)
for l in lists:
    seen_albums, seen_artists = set(), set()
    for i in l['items']:
        a = i['album_id']
        if a and a not in seen_albums:
            seen_albums.add(a)
            album_lists[l['year']][a] += 1
            entries.append((l['year'], a, i['rank'] if l['ranked'] else None))
            spots.append((l['year'], a, i['rank'] if l['ranked'] else None, l['list'].rsplit(': ', 1)[0]))
            album_name[a] = (i['artist'], i['title'])
        for ar in i['artist_ids']:
            artist_name[ar][i['artist']] += 1
            if a:
                artist_albums[(l['year'], ar)][a] += 1
            if ar not in seen_artists:
                seen_artists.add(ar)
                artist_lists[l['year']][ar] += 1

def pct(num, den):
    return round(100 * num / den, 1)

def buckets(spec, values):
    return [{'label': label, 'pct': pct(sum(lo <= v <= hi for v in values), len(values)),
             'n': sum(lo <= v <= hi for v in values)} for label, lo, hi in spec]

BIG = 10 ** 6
out = {'generated': datetime.date.today().isoformat(), 'first_year': full[0], 'last_year': full[-1],
       'partial_year': years[-1] if years[-1] > LAST_FULL else None}
out['n_lists'] = sum(n_lists[y] for y in full)
out['n_entries'] = sum(1 for y, _, _ in entries if y <= LAST_FULL)

# --- Same year: is an album on more than one list? ---
counts = [v for y in full for v in album_lists[y].values()]
out['n_albums'] = len(counts)
out['album_on_another'] = pct(sum(v >= 2 for v in counts), len(counts))
shared = [album_lists[y][a] >= 2 for y, a, _ in entries if y <= LAST_FULL]
out['slot_on_another'] = pct(sum(shared), len(shared))
out['list_counts'] = buckets([('1 list only', 1, 1), ('2 lists', 2, 2), ('3 to 5', 3, 5), ('6 to 10', 6, 10),
                              ('11 to 20', 11, 20), ('21 or more', 21, BIG)], counts)
# Two readings of "ranked here, on another list too?": every pick counted (a consensus album counts
# once per list that ranked it), and every album counted once by the best rank any list gave it.
best_rank = {}
for y, a, r in entries:
    if y <= LAST_FULL and r:
        best_rank[(y, a)] = min(r, best_rank.get((y, a), r))
out['by_rank'], out['by_best_rank'] = [], []
for label, lo, hi in [('#1', 1, 1), ('#2 to 5', 2, 5), ('#6 to 10', 6, 10), ('#11 to 25', 11, 25),
                      ('#26 to 50', 26, 50), ('#51 to 100', 51, 100)]:
    hit = [album_lists[y][a] >= 2 for y, a, r in entries if y <= LAST_FULL and r and lo <= r <= hi]
    out['by_rank'].append({'label': label, 'pct': pct(sum(hit), len(hit)), 'n': len(hit)})
    hit = [album_lists[y][a] >= 2 for (y, a), r in best_rank.items() if lo <= r <= hi]
    out['by_best_rank'].append({'label': label, 'pct': pct(sum(hit), len(hit)), 'n': len(hit)})
out['consensus'] = []
for y in reversed(years):
    a, n = max(album_lists[y].items(), key=lambda kv: kv[1])
    out['consensus'].append({'label': str(y) + (' so far' if y > LAST_FULL else ''), 'name': ' – '.join(album_name[a]),
                             'pct': pct(n, n_lists[y]), 'lists': n, 'of': n_lists[y]})

# Ranked highest, most consistently: each ranked list gives an album 100 points for #1 down to 1 point
# for #100, so many low placings count for less than fewer high ones. The score is the share of the
# points an album could have had if every ranked list that year had put it at #1.
out['top_ranked'] = []
for y in full:
    ranked = [l for l in lists if l['year'] == y and l['ranked']]
    points, ranks = collections.Counter(), collections.defaultdict(list)
    for l in ranked:
        seen = set()
        for i in l['items']:
            a = i['album_id']
            if a and a not in seen and i['rank']:
                seen.add(a)
                points[a] += max(0, 101 - i['rank'])
                ranks[a].append(i['rank'])
    for a, p in points.most_common(5):
        out['top_ranked'].append({'label': str(y), 'name': ' – '.join(album_name[a]), 'pct': pct(p, 100 * len(ranked)),
                                  'lists': len(ranks[a]), 'of': len(ranked), 'avg': round(sum(ranks[a]) / len(ranks[a]), 1)})
out['top_ranked'] = sorted(out['top_ranked'], key=lambda r: -r['pct'])[:15]

# --- Later years: does the artist make a list again? ---
# An album that lands on lists in two different years (a late-year release) is one appearance, not a
# comeback: an artist counts for a year only with an album that had not been listed in an earlier year.
album_first = {}
for y in years:
    for a in album_lists[y]:
        album_first.setdefault(a, y)
on = {y: {ar for (yy, ar), albums in artist_albums.items() if yy == y and any(album_first[a] == y for a in albums)}
      for y in full}
appearances = collections.defaultdict(list)  # artist -> sorted years they made any list
for y in full:
    for ar in on[y]:
        appearances[ar].append(y)
out['n_artists'] = len(appearances)

out['return_within'] = []
for k in range(1, 11):
    num = den = 0
    for y in full:
        if y + k > LAST_FULL:
            continue
        later = set().union(*[on[z] for z in range(y + 1, y + k + 1)])
        num += len(on[y] & later)
        den += len(on[y])
    out['return_within'].append({'k': k, 'pct': pct(num, den), 'n': den})

# Odds of an (n+1)th year on a list within WINDOW years of the nth, for artists with a full window.
out['next_time'] = []
ordinal = {2: '2nd', 3: '3rd', 4: '4th', 5: '5th', 6: '6th', 7: '7th', 8: '8th'}
for n in range(1, 8):
    reached = [ys for ys in appearances.values() if len(ys) >= n and ys[n - 1] + WINDOW <= LAST_FULL]
    again = sum(len(ys) > n and ys[n] - ys[n - 1] <= WINDOW for ys in reached)
    if len(reached) >= 50:
        out['next_time'].append({'label': ordinal[n + 1] + ' time', 'pct': pct(again, len(reached)), 'n': len(reached)})

# Of artists first seen at least 10 years before the last full year, how many years did they reach?
early = [ys for ys in appearances.values() if ys[0] + 10 <= LAST_FULL]
out['reach_cohort'] = {'through': LAST_FULL - 10, 'n': len(early)}
out['reach'] = [{'label': ('%d or more years' % n), 'pct': pct(sum(len(ys) >= n for ys in early), len(early)),
                 'n': sum(len(ys) >= n for ys in early)} for n in range(2, 8)]

out['by_strength'] = []
for label, lo, hi in [('1 list', 1, 1), ('2 to 4 lists', 2, 4), ('5 to 9 lists', 5, 9), ('10 to 19 lists', 10, 19),
                      ('20 or more lists', 20, BIG)]:
    num = den = 0
    for y in full:
        if y + WINDOW > LAST_FULL:
            continue
        later = set().union(*[on[z] for z in range(y + 1, y + WINDOW + 1)])
        group = {ar for ar, n in artist_lists[y].items() if lo <= n <= hi and ar in on[y]}
        num += len(group & later)
        den += len(group)
    out['by_strength'].append({'label': label, 'pct': pct(num, den), 'n': den})

top = sorted(appearances.items(), key=lambda kv: (-len(kv[1]), artist_name[kv[0]].most_common(1)[0][0]))[:12]
out['most_years'] = [{'label': artist_name[ar].most_common(1)[0][0], 'years': len(ys), 'of': len(full),
                      'pct': pct(len(ys), len(full))} for ar, ys in top]

# --- Examples for the three headline figures ---
# Each pool is a uniform random sample of the same population its figure is computed from,
# so shuffling through a pool shows "yes" about as often as the figure says.
rng = random.Random(2026)
N_EXAMPLES = 240
def named(a):  # compilations make a confusing example sentence
    return album_name[a][0].strip().lower() not in ('', 'various artists', 'various')
ex_albums = rng.sample([(y, a) for y in full for a in album_lists[y] if named(a)], N_EXAMPLES)
ex_spots = rng.sample([s for s in spots if s[0] <= LAST_FULL and named(s[1])], N_EXAMPLES)
ex_artists = rng.sample([(y, ar) for y in full if y + 10 <= LAST_FULL for ar in on[y]], N_EXAMPLES)
def artist_example(y, ar):
    back = next((z for z in appearances[ar] if y < z <= y + 10), None)
    return {'a': artist_name[ar].most_common(1)[0][0], 'y': y, 'n': artist_lists[y][ar],
            'by': back, 'bn': artist_lists[back][ar] if back else 0}
out['examples'] = {
    'albums': [{'a': album_name[a][0], 't': album_name[a][1], 'y': y, 'n': album_lists[y][a]} for y, a in ex_albums],
    'spots': [{'p': p, 'y': y, 'r': r, 'a': album_name[a][0], 't': album_name[a][1], 'n': album_lists[y][a] - 1}
              for y, a, r, p in ex_spots],
    'artists': [artist_example(y, ar) for y, ar in ex_artists],
}

# Self-check: the pieces have to agree with each other.
assert sum(b['n'] for b in out['list_counts']) == out['n_albums']
assert out['return_within'][0]['pct'] <= out['return_within'][-1]['pct']
assert all(0 <= r['pct'] <= 100 for k in ('by_rank', 'by_best_rank', 'top_ranked', 'next_time', 'reach', 'by_strength') for r in out[k])
yes = {'albums': sum(e['n'] > 1 for e in out['examples']['albums']), 'spots': sum(e['n'] > 0 for e in out['examples']['spots']),
       'artists': sum(bool(e['by']) for e in out['examples']['artists'])}
for key, target in (('albums', out['album_on_another']), ('spots', out['slot_on_another']), ('artists', out['return_within'][-1]['pct'])):
    assert abs(100 * yes[key] / N_EXAMPLES - target) < 8, (key, yes[key], target)  # sample should sit near its figure

dest = os.path.join(HERE, '..', '_data', 'year_end_stats.json')
json.dump(out, open(dest, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for k in ('n_lists', 'n_entries', 'n_albums', 'n_artists', 'album_on_another', 'slot_on_another'):
    print(k, out[k])
for k in ('return_within', 'next_time', 'reach', 'by_strength', 'most_years'):
    print(k, [(r.get('label', r.get('k')), r.get('pct'), r.get('n', r.get('years'))) for r in out[k]])
print('reach cohort', out['reach_cohort'])
print('example yes rates', {k: round(100 * v / N_EXAMPLES, 1) for k, v in yes.items()})
for k, v in out['examples'].items():
    print(k, v[:3])
