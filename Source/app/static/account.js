const accountNav = document.querySelector('#accountNav');
const gate = document.createElement('div');
gate.className = 'modal';
gate.style.zIndex = '30';
gate.innerHTML = `<form class="dialog" style="max-width:420px" id="accountForm">
  <button type="button" class="close" id="closeAccount" style="float:right" aria-label="Đóng">×</button>
  <div class="eyebrow">Papertrail Research</div><h2 id="accountTitle" style="margin-top:12px">Đăng nhập</h2>
  <div class="field"><label>Email</label><input name="email" type="email" required autocomplete="email"></div>
  <div class="field"><label>Mật khẩu</label><input name="password" type="password" minlength="8" maxlength="128" required autocomplete="current-password"></div>
  <p id="accountError" role="alert" style="color:#a03930"></p>
  <button class="primary" type="submit" style="width:100%;height:44px" id="accountSubmit">Đăng nhập</button>
  <button class="secondary" type="button" id="accountSwitch" style="width:100%;margin-top:10px">Tạo tài khoản</button>
</form>`;
document.body.append(gate);
gate.querySelector('#closeAccount').onclick = () => gate.classList.remove('open');
let registering = false;
gate.querySelector('#accountSwitch').onclick = () => {
  registering = !registering;
  const label = registering ? 'Đăng ký' : 'Đăng nhập';
  gate.querySelector('#accountTitle').textContent = label;
  gate.querySelector('#accountSubmit').textContent = label;
  gate.querySelector('#accountSwitch').textContent = registering ? 'Đã có tài khoản' : 'Tạo tài khoản';
  gate.querySelector('#accountError').textContent = '';
};
let accountReady = false;
function signedIn(email, role) {
  accountReady = true;
  gate.classList.remove('open');
  accountNav.replaceChildren();
  const label = document.createElement('span');
  label.textContent = email;
  label.style.cssText = 'font-size:12px;color:#547166;max-width:150px;overflow:hidden;text-overflow:ellipsis';
  const logout = document.createElement('button');
  logout.className = 'secondary'; logout.textContent = 'Đăng xuất';
  accountNav.append(label, logout);
  if (role === 'admin') {
    const adminLink = document.createElement('a');
    adminLink.href = '/ui/admin.html'; adminLink.textContent = 'Quản trị';
    adminLink.className = 'secondary'; accountNav.prepend(adminLink);
  }
  logout.onclick = async () => {
    await fetch('/auth/logout', {method:'POST'});
    location.reload();
  };
  loadDocs();
  loadMyUploads();
}
const uploadPanel = document.createElement('div');
uploadPanel.className = 'card';
uploadPanel.hidden = true;
document.querySelector('.side').append(uploadPanel);
async function loadMyUploads() {
  try {
    const response = await fetch('/uploads/mine');
    if (!response.ok) return;
    const rows = await response.json();
    uploadPanel.replaceChildren();
    uploadPanel.hidden = false;
    const heading = document.createElement('h3');
    heading.textContent = 'Tài liệu của tôi';
    uploadPanel.append(heading);
    const count = document.createElement('p');
    count.className = 'small'; count.textContent = rows.length + ' tài liệu đã lưu';
    const manage = document.createElement('button');
    manage.className = 'addbtn'; manage.textContent = 'Quản lý tài liệu';
    manage.onclick = () => openMyDocuments();
    uploadPanel.append(count, manage);
  } catch (_) {}
}
function showAccountForm(isRegister) {
  if (registering !== isRegister) gate.querySelector('#accountSwitch').click();
  gate.classList.add('open');
  gate.querySelector('[name=email]').focus();
}
document.querySelector('#loginNav').onclick = () => showAccountForm(false);
document.querySelector('#registerNav').onclick = () => showAccountForm(true);
gate.querySelector('form').onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target), button = gate.querySelector('#accountSubmit');
  button.disabled = true;
  try {
    const r = await fetch('/auth/' + (registering ? 'register' : 'login'), {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({email:f.get('email'),password:f.get('password')})});
    const data = await r.json();
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Kiểm tra email và mật khẩu');
    e.target.reset(); signedIn(data.email, data.role);
  } catch (err) { gate.querySelector('#accountError').textContent = err.message; }
  finally { button.disabled = false; }
};
papersEl.innerHTML = '<div class="empty">Chào mừng đến Papertrail. Đăng nhập hoặc đăng ký để xem kho tài liệu của bạn.</div>';
document.querySelector('#count').textContent = '';
fetch('/health').then(r => r.json()).then(h => {
  document.querySelector('#apiStatus').textContent = h.database_configured ? 'Đã kết nối' : 'Chưa cấu hình DB';
}).catch(() => { document.querySelector('#apiStatus').textContent = 'Ngoại tuyến'; });
fetch('/auth/me').then(async r => {if(r.ok) {const u=await r.json(); signedIn(u.email,u.role)}}).catch(()=>{});
for (const id of ['searchBtn', 'addBtn']) {
  document.getElementById(id).addEventListener('click', e => {
    if (!accountReady) {
      e.preventDefault();
      e.stopImmediatePropagation();
      showAccountForm(false);
    }
  }, true);
}

const addForm = document.querySelector('#addForm');
const fileField = document.createElement('div');
fileField.className = 'field';
fileField.innerHTML = `<label for="pdfFile">Chọn tài liệu PDF (tối đa 30 MB)</label><input id="pdfFile" type="file" accept="application/pdf,.pdf">`;
addForm.querySelector('.dialoghead').after(fileField);
document.querySelector('#addBtn').textContent = '＋ Tải PDF / thêm bài báo';
document.querySelector('#addBtn').previousElementSibling.textContent = 'Chọn PDF để tự trích nội dung và lưu vào kho, hoặc nhập thông tin bài báo.';
//Thêm bài báo
addForm.onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(addForm), file = document.querySelector('#pdfFile').files[0];//
  const button = addForm.querySelector('[type=submit]'); button.disabled = true;
  try {
    let r;
    if (file) {
      const params = new URLSearchParams({file_name:file.name,title:f.get('title').trim(),authors:f.get('authors').trim()});
      if (f.get('publication_year')) params.set('publication_year', f.get('publication_year'));
      if (f.get('source_url').trim()) params.set('source_url', f.get('source_url').trim());
      //Khi có PDF, giao diện gửi file lên máy chủ ở dòng này, máy chủ sẽ trích xuất nội dung và lưu vào kho
      r = await fetch('/documents/upload?' + params, {method:'POST',headers:{'Content-Type':'application/pdf'},body:file});//
    } else {
      r = await fetch('/documents', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        title:f.get('title').trim(),authors:f.get('authors').trim()||null,
        publication_year:f.get('publication_year')?Number(f.get('publication_year')):null,
        source_url:f.get('source_url').trim()||null,doi:null,file_name:f.get('file_name').trim()||null})});
    }
    const data = await r.json();
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Không lưu được bài báo');
    document.querySelector('#addModal').classList.remove('open'); addForm.reset();
    toast('Đã lưu bài báo vào kho');
    loadDocs(); loadMyUploads();
    if (file) showDetail(data.id);
  } catch(err) {toast(err.message)} finally {button.disabled = false}
};
