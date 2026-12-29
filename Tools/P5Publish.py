from pathlib import Path
import json,wave,sys,math,array,itertools
root=Path(__file__).resolve().parents[1]
takes=root/'Saved/BreezeTTS2/takes-cg-v31'
preview='--preview' in sys.argv
out=takes/'preview' if preview else root/'Content/Data/P5Voice'
out.mkdir(exist_ok=True)
def dialogue_pauses(pcm,name):
    # The CG has long dramatic holds. Keep breaths and speaking rate intact.
    peak=max(map(abs,pcm))
    frames=range(0,len(pcm),240)
    quiet=lambda j:max(map(abs,pcm[j:j+240]))<peak*.006
    cuts=[]
    for silent,group in itertools.groupby(frames,key=quiet):
        span=list(group)
        if silent and len(span)>50:
            # Keep "我叫海人" together, then let him gather his breath.
            edge=1440 if name=='a_follow_0' and span[0]<24000 else 5040
            cuts.append((span[0]+edge,span[-1]-edge))
    for lo,hi in reversed(cuts):
        for j in range(96):
            pcm[lo-1-j]=round(pcm[lo-1-j]*j/96)
            pcm[hi+j]=round(pcm[hi+j]*j/96)
        del pcm[lo:hi]
    return pcm
groups=json.loads((root/'Content/Data/threebody-adventure-next.json').read_text(encoding='utf-8-sig'))['dialogues']
table=json.loads((root/'Content/Data/Localization/GameText.json').read_text(encoding='utf-8-sig'))
groups.append({'key':'box','lines':[{'id':key} for key,row in table.items() if key.startswith('BoxSteps.') and row.get('voice')]})
for g in groups:
    for i,l in enumerate(g['lines']):
        name=f"{g['key']}_{i}"
        if name not in sys.argv[1:]:continue
        row=table[l['id']]
        if not (row.get('speaker') or row.get('role')): continue
        line=row['zh-Hans'] if row.get('role') else table[row['speaker']]['zh-Hans']+'：'+row['zh-Hans']
        clip=row.get('voice',l['id'])
        if not preview and not row.get('voice'):
            raise ValueError(f"Set voice in GameText.json before publishing {l['id']}")
        if not all(c.isalnum() or c in '._-' for c in clip): raise ValueError(clip)
        target=out/(clip+'.pcm')
        with wave.open(str(takes/(name+'.wav'))) as f:
            assert (f.getnchannels(),f.getsampwidth(),f.getframerate())==(1,2,24000)
            pcm=array.array('h',f.readframes(f.getnframes()))
        assert 14400<len(pcm)<456000 and max(map(abs,pcm))>300
        pcm=dialogue_pauses(pcm,name)
        # Gate only for loudness analysis. Preserve pauses and breaths in the take.
        blocks=[sum(x*x for x in pcm[j:j+1200])/1200 for j in range(0,len(pcm),1200)]
        active=[v for v in blocks if v>max(blocks)*.0025]
        gain=min(28500/max(map(abs,pcm)),3100/math.sqrt(sum(active)/len(active)),3.)
        data=array.array('h',(round(x*gain*min(1,j/120,(len(pcm)-1-j)/240)) for j,x in enumerate(pcm)))
        if preview:
            with wave.open(str(out/(name+'.wav')),'wb') as audio:
                audio.setparams((1,2,24000,0,'NONE','NONE'))
                audio.writeframes(data.tobytes())
            print(name,round(len(data)/24000,3))
            continue
        dest=target.with_suffix('.tmp')
        dest.write_bytes(data.tobytes())
        dest.replace(target)
        print(name,line,len(pcm)/24000,round(gain,2),target.name)
