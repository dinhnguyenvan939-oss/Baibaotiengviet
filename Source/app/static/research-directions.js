function mountResearchDirections(documentId) {
  const anchor = document.querySelector('#analysisResult');
  const trigger = document.createElement('button');
  trigger.className = 'secondary';
  trigger.type = 'button';
  trigger.textContent = 'Gợi ý hướng nghiên cứu';
  const panel = document.createElement('section');
  panel.className = 'analysis-box';
  panel.hidden = true;
  panel.innerHTML = `
    <h3>Gợi ý hướng nghiên cứu</h3>
    <p class="small">Khi tạo gợi ý, các trích đoạn từ bài này và bài liên quan trong kho được gửi đến Gemini. Hãy kiểm tra dẫn chứng trước khi chọn đề tài.</p>
    <label style="display:block;margin-top:12px">Mối quan tâm của bạn (không bắt buộc)
      <textarea class="my-focus" maxlength="500" rows="2" placeholder="Ví dụ: ưu tiên giải pháp phù hợp dữ liệu tiếng Việt" style="display:block;width:100%;margin:7px 0;padding:10px;border:1px solid var(--line);border-radius:9px;font:inherit"></textarea>
    </label>
    <button type="button" class="primary generate-directions" style="height:40px">Tạo gợi ý</button>
    <div class="directions-output" aria-live="polite"></div>`;
  anchor.after(panel);
  anchor.before(trigger);
  const focus = panel.querySelector('.my-focus');
  const generate = panel.querySelector('.generate-directions');
  const output = panel.querySelector('.directions-output');
  let loaded = false, savedFocus = null;
  function message(text) { output.replaceChildren(); const p=document.createElement('p');p.className='small';p.textContent=text;output.append(p); }
  function render(data) {
    output.replaceChildren();
    const result=data.result || {};
    const note=document.createElement('p');note.className='small';note.textContent=result.scope_note || 'Các hướng dưới đây cần được kiểm chứng thêm.';
    output.append(note);
    const sources=new Map((result.sources||[]).map(s=>[s.document_id,s]));
    for(const [index,d] of (result.directions||[]).entries()) {
      const card=document.createElement('div');card.className='analysis-box';
      const title=document.createElement('h3');title.textContent=(index+1)+'. '+d.title;card.append(title);
      for(const [key,label] of [['rationale','Cơ sở đề xuất'],['research_question','Câu hỏi nghiên cứu'],['approach','Cách tiếp cận'],['needed_data','Dữ liệu cần có'],['limitations','Giới hạn cần kiểm tra']]) {
        const h=document.createElement('h3');h.textContent=label;const p=document.createElement('p');p.textContent=d[key]||'Chưa có thông tin.';card.append(h,p);
      }
      for(const e of d.evidence||[]) {
        const source=sources.get(e.document_id);
        const quote=document.createElement('div');quote.className='evidence';
        const text=document.createElement('i');text.textContent='“'+e.quote+'”';
        const line=document.createElement('div');line.className='small';line.textContent=(source?.title||'Bài báo')+' · Trang '+(e.page_number??'chưa rõ');
        quote.append(text,line);
        if(source) {
          const open=document.createElement('button');open.type='button';open.className='secondary';open.textContent='Mở bài nguồn';
          open.onclick=()=>showDetail(source.document_id);quote.append(open);
        }
        card.append(quote);
      }
      output.append(card);
    }
    savedFocus=data.focus||'';generate.textContent='Tạo lại gợi ý';
  }
  trigger.onclick=async()=>{
    panel.hidden=!panel.hidden;
    if(panel.hidden||loaded)return;
    message('Đang kiểm tra gợi ý đã lưu…');
    try {
      const r=await fetch('/documents/'+documentId+'/research-directions');
      if(!r.ok)throw Error('Không tải được gợi ý đã lưu');
      const data=await r.json();loaded=true;
      if(data){focus.value=data.focus||'';render(data)}else message('Nhập mối quan tâm nếu cần rồi tạo gợi ý.');
    } catch(error){message(error.message)}
  };
  generate.onclick=async()=>{
    const value=focus.value.trim();generate.disabled=true;message('Đang tổng hợp nguồn và tạo gợi ý…');
    try {
      const r=await fetch('/documents/'+documentId+'/research-directions',{method:'POST',
        headers:{'Content-Type':'application/json'},body:JSON.stringify({focus:value,refresh:savedFocus===value})});
      const data=await r.json();
      if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Không tạo được gợi ý');
      loaded=true;render(data);
    } catch(error){message(error.message)}
    finally{generate.disabled=false}
  };
}
