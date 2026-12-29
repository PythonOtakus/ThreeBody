from pathlib import Path
import subprocess as sp,json
d=Path.cwd()
files=[d.parent/'ThreeBody-Opening-V2.mp4']+[d/f'S{i:02}.mp4' for i in range(9,17)]
files[2]=d/'Bo/S10.mp4'
frames=[1060,171,168,99,117,145,79,145,221]
starts=[0,0,0,7,0,98,9,8,0]
cuts=[sum(frames[:i])/24 for i in range(10)]
print(cuts,flush=True)
g=[]
for i,(a,n) in enumerate(zip(starts,frames)):
 g.append(f'[{i}:v]trim=start_frame={a}:end_frame={a+n},setpts=PTS-STARTPTS,pad=1920:1080:0:12,setsar=1,format=yuv420p[v{i}]')
g.append(''.join(f'[v{i}]' for i in range(9))+'concat=n=9:v=1:a=0[v]')
labels=[]
def sound(i,start,offset,dur,gain,fade=.15):
 j=len(labels);lbl=f'[a{j}]';labels.append(lbl)
 g.append(f'[{i}:a]atrim=start={offset}:duration={dur},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d={fade},afade=t=out:st={dur-fade}:d={fade},volume={gain}dB,adelay={round(start*48000)}S:all=1'+lbl)
for i in [0,1,2,7,8]:
 sound(i,cuts[i],starts[i]/24,frames[i]/24,0,.085 if i!=8 else .25)
sound(3,cuts[3]-.28,0,4.95,-4,.3)
sound(4,cuts[4]-.24,0,5.12,-6,.22)
sound(5,cuts[5]-98/24,0,10.1,0,.12)
sound(6,cuts[6]-.29,.1,4.24,-3,.3)
for i in range(12):
 start=cuts[1]-1+i*4.15
 if start+1<cuts[-1]: sound(3,start,0,min(4.95,cuts[-1]-start),-18,.78)
g=[s.replace('aresample=48000,','aresample=48000,asetrate=53000,aresample=48000,atempo=0.90566,equalizer=f=2600:t=q:w=1:g=2,atrim=duration=7,') if s.startswith('[2:a]') else s for s in g]
g.append(''.join(labels)+f'amix=inputs={len(labels)}:duration=longest:normalize=0,alimiter=limit=0.96:latency=1,apad,atrim=duration={cuts[-1]}[a]')
f=d.parent/'ThreeBody-Opening-V3.1.mp4'
def run(args):sp.run(['C:/ffmpeg/bin/ffmpeg.exe','-v','error','-y']+args,check=True)
run([a for p in files for a in ['-threads','2','-i',str(p)]]+['-filter_complex_threads','3','-filter_complex',';'.join(g),'-map','[v]','-map','[a]','-c:v','libx264','-threads','4','-crf','16','-preset','veryfast','-c:a','aac','-b:a','192k','-movflags','+faststart',str(f)])
sp.run(['C:/ffmpeg/bin/ffprobe.exe','-v','error','-show_entries','stream=width,height,duration,nb_frames,codec_name','-of','csv',str(f)])

run(['-ss','44.16667','-i',str(f),'-t','14.125','-c:v','libx264','-threads','4','-preset','veryfast','-crf','17','-c:a','aac','Bo/dialogue.mp4'])
