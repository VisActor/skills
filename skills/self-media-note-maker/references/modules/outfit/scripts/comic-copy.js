/* Adapted from editorial-comic: measured wrap, with punctuation retention. */
(function(root){
function wrap(value,width,size){
 const rows=[];let line='',used=0;
 for(const ch of String(value||'')){
  const advance=/[MW@%]/.test(ch)?size:/[\x00-\x7f]/.test(ch)?size*.65:size;
  if(ch==='\n'){rows.push(line);line='';used=0;continue;}
  if(used+advance>width&&line){
   if(/[，。！？、；：）》」』】,.!?;:]/.test(ch)&&Array.from(line).length>1){
    const chars=Array.from(line),last=chars.pop();rows.push(chars.join(''));line=last;used=/[\x00-\x7f]/.test(last)?size*.65:size;
   }else{rows.push(line);line='';used=0;}
  }
  line+=ch;used+=advance;
 }
 if(line)rows.push(line);return rows;
}
root.ComicContent={wrap};
})(window);
