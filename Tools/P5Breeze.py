"""Run from Saved/BreezeTTS2 using the isolated Breeze environment."""
import sys, json, time
from pathlib import Path
repo = next(Path('repo').glob('breeze-tts-*')).resolve()
sys.path.insert(0, str(repo))
import torch
torch.set_num_threads(6)
import infer as b
import models.fast_streaming as fs
import soundfile as sf
# CPU eager only. The upstream launcher rejects CPU even with all graphs off.
src = Path(fs.__file__).read_text(encoding="utf8")
assert 'if self.device.type != "cuda":' in src
exec(compile(src.replace('if self.device.type != "cuda":','if self.device.type != "cuda" and (self.device.type != "cpu" or self.fast_enabled):'),fs.__file__,'exec'), vars(fs))
# Final CG V3.1. In/out seconds include the natural onset and tail, excluding footsteps.
voices={
    '海人':(137,'hai',45.08,48.93,'天都亮了，再走一会儿就暖和了。'),
    '追随者':(240,'bo',53.12,57.32,'你怎么知道，太阳就快出来了？'),
    '周文王':(361,'king',69.57,73.12,'天亮了，太阳也未必肯出来。')}
def extract_refs():
    import subprocess
    folder=Path('cg-ref')
    folder.mkdir(exist_ok=True)
    for _,name,start,end,_ in voices.values():
        file=folder/(name+'-v31.wav')
        if file.exists(): continue
        subprocess.run(['C:/ffmpeg/bin/ffmpeg.exe','-v','error','-ss',str(start),'-i',
            '../../Content/Movies/TianJiangMing.mp4','-t',str(round(end-start,3)),
            '-vn','-ac','1','-ar','24000','-af','highpass=f=85',str(file)],check=True)
extract_refs()
data=json.loads(Path('../../Content/Data/threebody-adventure-next.json').read_text(encoding='utf-8-sig'))
table=json.loads(Path('../../Content/Data/Localization/GameText.json').read_text(encoding='utf-8-sig'))
groups={g['key']:g['lines'] for g in data['dialogues']}
groups['box']=[{'id':key} for key,row in table.items() if key.startswith('BoxSteps.') and row.get('voice')]
out=Path('takes-cg-v31')
out.mkdir(exist_ok=True)
tok,model,codec=b.load_runtime(Path('model').resolve(),device='cpu',attn_implementation='eager')
b.update_generation_config_for_breeze(model)
model.float()
rt=fs.FastBreezeStreamingRuntime(model,codec,fs.FastStreamingConfig(max_new_tokens=300,max_seq_len=2048,fast_all=False,repetition_penalty=1.1),tokenizer=tok)
for key in sys.argv[1:] or ['a_follow','a_box_help','c_handoff']:
    for i,line in enumerate(groups[key]):
        dest=out/f'{key}_{i}.wav'
        if dest.exists(): continue
        row=table[line['id']]
        speaker=row.get('role') or (table[row['speaker']]['zh-Hans'] if row.get('speaker') else None)
        if not speaker: continue
        if speaker not in voices:
            print('No CG reference for',speaker,line['id'])
            continue
        seed,ref,_,_,transcript=voices[speaker]
        text=row['zh-Hans'].split('『')[-1].split('』')[0].replace('朝歌','招歌')
        print(time.ctime(),dest,text)
        req=dict(id='line',speaker='S0',text=text,ref_audio_path=str(Path('cg-ref')/(ref+'-v31.wav')),ref_text=transcript)
        b.set_all_seeds(seed)
        inputs=b.prepare_inputs(tok,codec,model,[req],b.get_template(b.select_template_name(req)),guidance_scale=1.,guidance_scale_ref=None,guidance_scale_ins=None)
        tmp=dest.with_suffix('.part.wav')
        with sf.SoundFile(tmp,'w',rt.sample_rate,1,subtype='PCM_16') as f:
            for chunk in rt.iter_audio_chunks(inputs,request_id='line',seed=seed):
                f.write(chunk.audio)
                f.flush()
        if not .6 < sf.info(tmp).duration < 19: raise RuntimeError(dest)
        tmp.replace(dest)
        print(time.ctime(),sf.info(dest).duration)
