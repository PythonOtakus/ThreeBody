import json,statistics
r=json.load(open('Saved/Stride/gripcycle.json'))
print(len(r),r[-1][0])
for i in range(4):
 s=list(zip(*[v[1][i] for v in r]))
 print(i,'head',max(s[1]),'left, right (median/max)',[(statistics.median(a),max(a)) for a in s[3:5]],'min torso',min(s[5]))
