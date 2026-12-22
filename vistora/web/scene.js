// Local Three.js r160, no CDN or API required.
import * as THREE from "./vendor/three.module.min.js";

const container=document.querySelector("#cinema-scene");
const motion=window.matchMedia("(prefers-reduced-motion: reduce)");
if(container && !motion.matches){
  try{
    const renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:"low-power"});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.6));
    renderer.outputColorSpace=THREE.SRGBColorSpace;
    renderer.setClearColor(0x000000,0);
    container.append(renderer.domElement);
    const scene=new THREE.Scene();
    const camera=new THREE.PerspectiveCamera(39,1,.1,100);
    camera.position.set(0,0,12.2);
    const root=new THREE.Group();scene.add(root);
    const light=new THREE.AmbientLight(0xd2dbff,2.2);scene.add(light);
    const key=new THREE.PointLight(0xb9a1ff,90,50);key.position.set(-3,4,5);scene.add(key);
    const rim=new THREE.PointLight(0x49c9ff,75,45);rim.position.set(4,-2,2);scene.add(rim);
    const edge=new THREE.PointLight(0xffc675,35,40);edge.position.set(1,3,-4);scene.add(edge);
    const metal=new THREE.MeshStandardMaterial({color:0x272b44,metalness:.78,roughness:.23});
    const glow=new THREE.MeshStandardMaterial({color:0x9b83fa,emissive:0x4832d4,emissiveIntensity:.7,metalness:.5,roughness:.28});
    const film=new THREE.MeshStandardMaterial({color:0x141828,metalness:.5,roughness:.35,side:THREE.DoubleSide});
    const reel=new THREE.Group();root.add(reel);
    // Two flanges with perforated holes (shape extrusion), hub, and film winding.
    const flange=new THREE.Shape();flange.absarc(0,0,2.3,0,Math.PI*2,false);
    for(let i=0;i<6;i++){
      const a=i*Math.PI/3,hole=new THREE.Path();hole.absarc(1.38*Math.cos(a),1.38*Math.sin(a),.62,0,Math.PI*2,true);flange.holes.push(hole);
    }
    const bore=new THREE.Path();bore.absarc(0,0,.28,0,Math.PI*2,true);flange.holes.push(bore);
    const flangeGeo=new THREE.ExtrudeGeometry(flange,{depth:.13,bevelEnabled:true,bevelThickness:.065,bevelSize:.065,bevelSegments:2,curveSegments:24});
    for(const z of [-.55,.42]){const mesh=new THREE.Mesh(flangeGeo,metal);mesh.position.z=z;reel.add(mesh);}
    const hub=new THREE.Mesh(new THREE.CylinderGeometry(.64,.64,1.05,48),glow);hub.rotation.x=Math.PI/2;reel.add(hub);
    const wound=new THREE.Mesh(new THREE.CylinderGeometry(1.85,1.85,.84,80,1,true),film);wound.rotation.x=Math.PI/2;reel.add(wound);
    for(let i=0;i<14;i++){const ring=new THREE.Mesh(new THREE.TorusGeometry(1.86-i*.024,.012,6,80),i%4===0?glow:metal);ring.position.z=-.4+i*.06;reel.add(ring);}
    for(const z of [-.56,.59]){const ring=new THREE.Mesh(new THREE.TorusGeometry(2.33,.038,10,100),glow);ring.position.z=z;reel.add(ring);}
    // A film strip made of successive translucent rectangles, arcing around the reel.
    const strip=new THREE.Group();root.add(strip);
    const frameGeo=new THREE.PlaneGeometry(.47,.7);
    for(let i=0;i<22;i++){const a=i*.245-2.3,r=3.05+i*.012;const frame=new THREE.Mesh(frameGeo,new THREE.MeshStandardMaterial({color:i%3===0?0x8168de:0x2f4c66,metalness:.25,roughness:.5,transparent:true,opacity:.68,side:THREE.DoubleSide}));frame.position.set(Math.cos(a)*r,Math.sin(a)*r,.25+Math.sin(i*.35)*.5);frame.rotation.z=a+Math.PI/2;strip.add(frame);}
    const stars=new Float32Array(280*3);
    let seed=1729;function rand(){seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;}
    for(let i=0;i<stars.length;i++)stars[i]=(rand()-.5)*16;
    const pointsGeo=new THREE.BufferGeometry();pointsGeo.setAttribute("position",new THREE.BufferAttribute(stars,3));
    const points=new THREE.Points(pointsGeo,new THREE.PointsMaterial({color:0xb7bdfe,size:.029,transparent:true,opacity:.67}));scene.add(points);
    let targetX=0,targetY=0,frameId=0,visible=true,last=0;
    const resize=()=>{const w=Math.max(container.clientWidth,1),h=Math.max(container.clientHeight,1);renderer.setSize(w,h);camera.aspect=w/h;camera.position.z=w<h?15:12.2;camera.updateProjectionMatrix();};
    const ro=new ResizeObserver(resize);ro.observe(container);resize();
    container.closest(".landing-hero").addEventListener("pointermove",e=>{const r=container.getBoundingClientRect();targetY=Math.max(-1,Math.min(1,(e.clientX-r.left-r.width/2)/(r.width/2)))*.36;targetX=Math.max(-1,Math.min(1,(e.clientY-r.top-r.height/2)/(r.height/2)))*.24;});
    const observer=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;});observer.observe(container);
    function draw(ms){frameId=requestAnimationFrame(draw);if(!visible||document.hidden)return;if(ms-last<1000/40)return;last=ms;const t=ms*.001;root.rotation.x+=(targetX-.18-root.rotation.x)*.045;root.rotation.y+=(targetY+.38-root.rotation.y)*.045;reel.rotation.z=t*.21;strip.rotation.z=-t*.038;root.position.y=Math.sin(t*.65)*.14;points.rotation.y=t*.012;renderer.render(scene,camera);}
    draw(0);container.classList.add("webgl-ready");
    window.addEventListener("pagehide",()=>{cancelAnimationFrame(frameId);ro.disconnect();observer.disconnect();renderer.dispose();},{once:true});
    motion.addEventListener("change",e=>{if(e.matches){cancelAnimationFrame(frameId);container.classList.remove("webgl-ready");renderer.domElement.hidden=true;}},{once:true});
  }catch(error){console.info("Vistora: CSS cinema scene fallback is active.");}
}
