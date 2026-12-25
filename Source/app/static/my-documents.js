const myDialog = document.createElement('dialog');
myDialog.id = 'myDocumentsDialog';
myDialog.className = 'dialog my-documents-dialog';
myDialog.innerHTML = `
  <div class="dialoghead"><h2>Tài liệu của tôi</h2><button type="button" class="close" id="closeMyDocs" aria-label="Đóng">×</button></div>
  <p class="small" id="myDocsError" role="alert" style="color:#a33530"></p>
  <section id="myDocsListView">
    <input id="myDocsSearch" class="my-input" placeholder="Tìm trong tài liệu của tôi" aria-label="Tìm tài liệu">
    <div id="myDocsRows"></div><div class="pager" id="myDocsPager"></div>
  </section>
  <section id="myDocsEditView" hidden>
    <button type="button" class="secondary" id="backMyDocs">← Danh sách</button>
    <h3 style="margin-top:18px">Thông tin bài báo</h3>
    <form id="myMetadataForm">
      <div class="field"><label>Tiêu đề</label><input name="title" required maxlength="500"></div>
      <div class="field"><label>Tác giả</label><input name="authors" maxlength="1000"></div>
      <div class="field"><label>Năm xuất bản</label><input name="publication_year" type="number" min="1000" max="2200"></div>
      <div class="field"><label>Liên kết nguồn</label><input name="source_url" type="url"></div>
      <div class="field"><label>DOI</label><input name="doi" maxlength="255"></div>
      <button class="primary" type="submit" style="height:40px">Lưu thông tin</button>
    </form>
    <hr><h3>Văn bản đã trích xuất</h3>
    <p class="small">Sửa văn bản sẽ xóa kết quả phân tích cũ để bạn có thể phân tích lại. PDF gốc giữ nguyên.</p>
    <div class="field"><label for="myChunkSelect">Chọn đoạn</label><select id="myChunkSelect" class="my-input"></select></div>
    <textarea id="myChunkText" rows="8" class="my-input" aria-label="Nội dung đoạn văn"></textarea>
    <button type="button" class="secondary" id="saveMyChunk">Lưu đoạn văn</button>
    <hr><h3>Thay PDF</h3>
    <p class="small">Thay PDF sẽ trích xuất lại văn bản và xóa kết quả phân tích cũ.</p>
    <input type="file" id="replaceMyPdf" accept="application/pdf,.pdf">
    <button type="button" class="secondary" id="saveMyPdf">Thay PDF</button>
  </section>`;
document.body.append(myDialog);
const myStyle = document.createElement('style');
myStyle.textContent = `
  .my-documents-dialog{border:1px solid var(--line);width:min(720px,94vw);max-height:90vh;overflow:auto;color:var(--ink)}
  .my-documents-dialog::backdrop{background:#14211db0}
  .my-documents-dialog .my-input{width:100%;padding:11px;border:1px solid #dce3de;border-radius:9px;font:inherit;margin:8px 0}
  .my-documents-dialog .my-row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:14px 0;border-bottom:1px solid var(--line)}
  .my-documents-dialog .my-actions{display:flex;gap:6px;flex-wrap:wrap}
  .my-documents-dialog hr{border:0;border-top:1px solid var(--line);margin:22px 0}
  .my-documents-dialog .danger{color:#a33530}
  .my-documents-dialog [hidden]{display:none!important}
`;
document.head.append(myStyle);
const myEl = id => document.getElementById(id);
let myRows = [], myPage = 1, myCurrent = null;
async function myCall(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Không thực hiện được yêu cầu');
  return data;
}
function myJson(method, body) {
  return {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)};
}
function myError(error) { myEl('myDocsError').textContent = error.message || String(error); }
function myButton(label, action, danger=false) {
  const b=document.createElement('button'); b.type='button'; b.className='secondary'+(danger?' danger':'');
  b.textContent=label; b.onclick=()=>Promise.resolve().then(action).catch(myError); return b;
}
async function openMyDocuments() {
  myEl('myDocsError').textContent=''; myEl('myDocsSearch').value=''; myPage=1;
  myDialog.showModal();
  try { await myList(); } catch(error) { myError(error); }
}
async function myList() {
  myCurrent=null; myEl('myDocsListView').hidden=false; myEl('myDocsEditView').hidden=true;
  myRows=await myCall('/uploads/mine'); myRenderList();
}
function myRenderList() {
  const q=myEl('myDocsSearch').value.trim().toLocaleLowerCase('vi');
  const rows=myRows.filter(d=>(d.title+' '+(d.authors||'')).toLocaleLowerCase('vi').includes(q));
  const pages=Math.max(1,Math.ceil(rows.length/10)); myPage=Math.min(myPage,pages);
  const box=myEl('myDocsRows'); box.replaceChildren();
  for(const d of rows.slice((myPage-1)*10,myPage*10)) {
    const row=document.createElement('div'); row.className='my-row';
    const title=document.createElement('strong'); title.textContent=d.title;
    const actions=document.createElement('div'); actions.className='my-actions';
    actions.append(myButton('Sửa',()=>myEdit(d.id)),myButton('Xóa',async()=>{
      if(!confirm('Xóa tài liệu này cùng văn bản và kết quả phân tích đã lưu?'))return;
      await myCall('/uploads/mine/'+d.id,{method:'DELETE'});
      await myList(); loadDocs(); loadMyUploads(); toast('Đã xóa tài liệu');
    },true));
    row.append(title,actions); box.append(row);
  }
  if(!rows.length) { const p=document.createElement('p'); p.className='small'; p.textContent='Chưa có tài liệu phù hợp.'; box.append(p); }
  const pager=myEl('myDocsPager'); pager.replaceChildren();
  const prev=myButton('← Trước',()=>{myPage--;myRenderList()}), next=myButton('Sau →',()=>{myPage++;myRenderList()});
  prev.disabled=myPage===1; next.disabled=myPage===pages;
  const label=document.createElement('span'); label.textContent='Trang '+myPage+' / '+pages;
  pager.append(prev,label,next);
}
async function myEdit(id) {
  myEl('myDocsError').textContent='';
  const d=await myCall('/uploads/mine/'+id); myCurrent=d;
  myEl('myDocsListView').hidden=true; myEl('myDocsEditView').hidden=false;
  const form=myEl('myMetadataForm');
  for(const key of ['title','authors','publication_year','source_url','doi']) form.elements[key].value=d[key]??'';
  const select=myEl('myChunkSelect'); select.replaceChildren();
  for(const chunk of d.chunks) {
    const option=document.createElement('option'); option.value=chunk.id;
    option.textContent='Trang '+(chunk.page_number||'—')+' · Đoạn '+(chunk.chunk_index+1); select.append(option);
  }
  select.disabled=!d.chunks.length; myEl('saveMyChunk').disabled=!d.chunks.length;
  myShowChunk(); myEl('replaceMyPdf').value='';
}
function myShowChunk() {
  const id=Number(myEl('myChunkSelect').value);
  myEl('myChunkText').value=myCurrent?.chunks.find(c=>c.id===id)?.text||'';
}
myEl('myMetadataForm').onsubmit=async e=>{
  e.preventDefault(); if(!myCurrent)return;
  const f=new FormData(e.target), body={title:f.get('title').trim(),authors:f.get('authors').trim()||null,
    publication_year:f.get('publication_year')?Number(f.get('publication_year')):null,
    source_url:f.get('source_url').trim()||null,doi:f.get('doi').trim()||null};
  try {await myCall('/uploads/mine/'+myCurrent.id,myJson('PATCH',body)); await myEdit(myCurrent.id);
    loadDocs(); loadMyUploads(); toast('Đã lưu thông tin');} catch(error){myError(error)}
};
myEl('saveMyChunk').onclick=async()=>{
  if(!myCurrent||!confirm('Lưu đoạn này và xóa kết quả phân tích cũ?'))return;
  const id=Number(myEl('myChunkSelect').value), text=myEl('myChunkText').value;
  try {await myCall('/uploads/mine/'+myCurrent.id+'/chunks/'+id,myJson('PATCH',{text}));
    await myEdit(myCurrent.id); myEl('myChunkSelect').value=String(id);myShowChunk();toast('Đã lưu văn bản');
  } catch(error){myError(error)}
};
myEl('saveMyPdf').onclick=async()=>{
  const file=myEl('replaceMyPdf').files[0]; if(!myCurrent||!file){myError(Error('Chọn PDF trước'));return}
  if(!confirm('Thay PDF và xóa văn bản, phân tích cũ?'))return;
  try {await myCall('/uploads/mine/'+myCurrent.id+'/pdf?'+new URLSearchParams({file_name:file.name}),
    {method:'PUT',headers:{'Content-Type':'application/pdf'},body:file});
    await myEdit(myCurrent.id);loadDocs();toast('Đã thay PDF');
  } catch(error){myError(error)}
};
myEl('myChunkSelect').onchange=myShowChunk;
myEl('myDocsSearch').oninput=()=>{myPage=1;myRenderList()};
myEl('backMyDocs').onclick=()=>{myEl('myDocsError').textContent='';myList().catch(myError)};
myEl('closeMyDocs').onclick=()=>myDialog.close();
