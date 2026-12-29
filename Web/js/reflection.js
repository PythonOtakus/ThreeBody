'use strict'
// Draw only the visible side of a horizontal surface. The reflected camera
// has an oblique near plane, so submerged ground and legs do not leak through.
function reflectingPlane(scene,mesh,dome,isLake,cx=-20,cz=-20,radius=14.7,surfaceY=-.5){
 const target=new T.WebGLRenderTarget(1,1,{generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter})
 const cam=new T.PerspectiveCamera(),clip=new T.Plane(),column=new T.Vector4(),corner=new T.Vector4()
 const forward=new V(),up=new V(),frustum=new T.Frustum(),projection=new T.Matrix4()
 const surface=isLake?surfaceY:0
 const sphere=new T.Sphere(new V(cx,surface,cz),radius)
 const reach=radius+24, nearR=radius+8
 const inputs={
 reflectionPixel:{value:new T.Vector2()},reflectedScene:{value:target.texture},mirrorVP:{value:new T.Matrix4()},reflectance:{value:0}
 }
 if(isLake)Object.assign(mesh.material.uniforms,inputs)
 else mesh.material.userData.inputs=inputs
 const uniforms=inputs,skip=[]
 scene.traverse(o=>{
 if(o.isPoints||o.userData.tiny||o.isInstancedMesh&&o.count>600||o.isSprite)skip.push(o)
 })
 const saved=new V(),flag=[]
 function update(gl,view){
 uniforms.reflectance.value=0
 if(!quality||view.position.y<surface+.035)return
 if(isLake){
 const d2=view.position.distanceToSquared(sphere.center)
 if(d2>reach*reach||mesh.material.uniforms.frost.value>.94)return
 frustum.setFromProjectionMatrix(projection.multiplyMatrices(view.projectionMatrix,view.matrixWorldInverse))
 if(!frustum.intersectsSphere(sphere))return
 uniforms.reflectance.value=1.-T.MathUtils.smoothstep(d2,nearR*nearR,reach*reach)
 }else uniforms.reflectance.value=1
 const width=gl.domElement.width,height=gl.domElement.height
 const scale=Math.min(isLake?.59:.5,960/width,640/height)
 const tw=Math.max(1,Math.ceil(width*scale)),th=Math.max(1,Math.ceil(height*scale))
 if(target.width!==tw||target.height!==th)target.setSize(tw,th)
 inputs.reflectionPixel.value.set(1/tw,1/th)
 cam.position.copy(view.position);cam.position.y=surface*2-view.position.y
 view.getWorldDirection(forward);forward.y*=-1
 up.set(0,1,0).applyQuaternion(view.quaternion);up.y*=-1
 cam.up.copy(up);cam.lookAt(forward.add(cam.position));cam.updateMatrixWorld()
 cam.near=view.near;cam.far=view.far
 const proj=cam.projectionMatrix.copy(view.projectionMatrix)
 clip.normal.set(0,1,0);clip.constant=-surface+.006;clip.applyMatrix4(cam.matrixWorldInverse)
 column.set(clip.normal.x,clip.normal.y,clip.normal.z,clip.constant)
 corner.set(Math.sign(column.x),Math.sign(column.y),1,1).applyMatrix4(view.projectionMatrixInverse)
 column.multiplyScalar(2/column.dot(corner))
 const e=proj.elements
 e[2]=column.x;e[6]=column.y;e[10]=column.z+1;e[14]=column.w
 cam.projectionMatrixInverse.copy(proj).invert()
 uniforms.mirrorVP.value.multiplyMatrices(proj,cam.matrixWorldInverse)
 const old=gl.getRenderTarget(),shadow=gl.shadowMap.autoUpdate
 gl.shadowMap.autoUpdate=false
 mesh.visible=false
 saved.copy(dome.position);dome.position.copy(cam.position);dome.updateMatrixWorld()
 for(const o of skip)if(o.visible){flag.push(o);o.visible=false}
 try{gl.setRenderTarget(target);gl.render(scene,cam)}
 finally{
 for(const o of flag)o.visible=true
 flag.length=0
 dome.position.copy(saved);dome.updateMatrixWorld();mesh.visible=true;gl.shadowMap.autoUpdate=shadow;gl.setRenderTarget(old)
 }
 }
 return {update,dispose:()=>target.dispose()}
}
function paving(){
 const mat=new T.MeshStandardMaterial({color:0xa8b6c9,metalness:.14,roughness:.51})
 mat.onBeforeCompile=sh=>{
 Object.assign(sh.uniforms,mat.userData.inputs)
 sh.uniforms.granite={value:imageMap('mineral')}
 sh.vertexShader='varying vec3 tile;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\ntile=position;')
 sh.fragmentShader='varying vec3 tile;uniform sampler2D granite,reflectedScene;uniform vec2 reflectionPixel;uniform mat4 mirrorVP;uniform float reflectance;\n'+sh.fragmentShader
 sh.fragmentShader=sh.fragmentShader.replace('#include <map_fragment>',`
 vec2 p=tile.xz;
 vec2 q=.005+.49*abs(fract(p*.092)*2.-1.)+vec2(.5,0.);
 vec3 slab=texture2D(granite,q).rgb;
 float surface=dot(slab,vec3(.33));
 float splash=sin(p.x*1.76+sin(p.y*1.45))+.74*cos(p.y*.94+p.x*.68)+.58*sin(p.x*4.56+p.y*.86);
 float wet=smoothstep(-.86,1.05,splash+surface*2.5);
 diffuseColor.rgb*=slab*(1.8-.65*wet);
 `).replace('#include <roughnessmap_fragment>',`
 float roughnessFactor=mix(.72,.29,wet);
 `).replace('#include <normal_fragment_maps>',`
 vec2 d=vec2(.00146,0.);
 vec2 slope=vec2(texture2D(granite,q+d).r-texture2D(granite,q-d).r,
 texture2D(granite,q+d.yx).r-texture2D(granite,q-d.yx).r);
 normal=normalize(normal+mat3(viewMatrix)*vec3(slope.x,0.,slope.y)*(.62-.52*wet));
 `).replace('#include <opaque_fragment>',`
 if(reflectance>.0){
 vec4 v=mirrorVP*vec4(tile,1.);
 vec2 screen=.5+.5*v.xy/max(v.w,.001);
 vec2 st=screen+(.018-.012*wet)*slope;
 vec2 dx=.53*reflectionPixel;
 float blur=1.47-wet*1.25;
 vec3 colour=.25*(texture2D(reflectedScene,st+dx,blur).rgb+texture2D(reflectedScene,st-dx,blur).rgb+
 texture2D(reflectedScene,st+vec2(-dx.x,dx.y),blur).rgb+texture2D(reflectedScene,st+vec2(dx.x,-dx.y),blur).rgb);
 float F=pow(1.-max(.0,normalize(cameraPosition-tile).y),3.);
 float fade=1.-smoothstep(28.,66.,distance(cameraPosition,tile));
 outgoingLight=mix(outgoingLight,colour*vec3(.87,.94,1.),(.08+.64*F)*(.24+.74*wet)*fade);
 }
 #include <opaque_fragment>
 `)
 }
 return mat
}
