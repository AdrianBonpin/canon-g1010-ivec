import json, sys
models_path, model_path = sys.argv[1], sys.argv[2]
d = json.load(open(models_path))
new = json.load(open(model_path))
d['models'] = [m for m in d['models'] if m.get('model') != new['model']]
d['models'].append(new)
d['models'].sort(key=lambda m: m['model'])
json.dump(d, open(models_path, 'w'), indent=1)
print('models now:', len(d['models']))
print('G1010 present:', any(m['model'] == 'G1010 series' for m in d['models']))
