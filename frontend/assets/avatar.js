export function init(dn, un){
  const s=(dn||"").trim()||(un||"").trim()||"?";
  try{const g=new Intl.Segmenter(undefined,{granularity:"grapheme"});
    return g.segment(s)[Symbol.iterator]().next().value?.segment.toUpperCase()||"?";}
  catch{return s[0].toUpperCase();}
}
export function color(id){
  let h=0; for(let i=0;i<id.length;i++) h=(h*31+id.charCodeAt(i))%360;
  return `hsl(${h},55%,45%)`;
}
export function render({userId, avatarUrl, displayName, username, size=44}){
  if (avatarUrl && avatarUrl.trim()) {
    const img=document.createElement("img");
    img.src=avatarUrl; img.width=size; img.height=size;
    img.style.cssText=`border-radius:50%;object-fit:cover;flex-shrink:0;width:${size}px;height:${size}px`;
    img.onerror=()=>img.replaceWith(letter());
    return img;
  }
  return letter();
  function letter(){
    const d=document.createElement("div");
    d.className="avatar"; d.style.width=size+"px"; d.style.height=size+"px";
    d.style.fontSize=Math.round(size*0.45)+"px"; d.style.background=color(userId||"x");
    d.textContent=init(displayName, username);
    return d;
  }
}
