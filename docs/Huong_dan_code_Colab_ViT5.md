# Hướng dẫn code Google Colab: thử nghiệm ViT5 tóm tắt tin tức tiếng Việt

Tài liệu này sắp xếp và giải thích các ô code trong notebook theo đúng thứ tự chạy, dành cho người mới học Python. Phạm vi hiện tại chỉ là thử ViT5 trên Colab với bài tin; chưa làm website, API hay cơ sở dữ liệu.

## 1. Thứ tự chạy notebook

1. Kiểm tra PyTorch/GPU.
2. Cài thư viện và kiểm tra phiên bản.
3. Tải tokenizer và ViT5 (chỉ tải lại nếu runtime reset hoặc thiếu biến).
4. Thử nhanh một bài ngắn (cell minh họa; có thể bỏ qua).
5. Với quy trình hiện tại: khai báo `test_articles` gồm ba bài.
6. Đếm token cho từng bài.
7. Chia bài thành chunks và kiểm tra kích thước từng phần.
8. Tóm tắt các chunks, lưu kết quả theo từng bài.
9. Tổng hợp các tóm tắt nhỏ.
10. Thử giới hạn đầu ra 220 token nếu muốn so sánh; đánh giá và ghi lỗi.

Luồng chính:

~~~text
article → tokenizer → chunks → ViT5 tóm tắt từng chunk
        → chunk_summaries → ViT5 tổng hợp → final_summary
~~~

### Runtime và biến trong Colab

Mỗi ô có thể dùng biến do ô chạy trước tạo ra. Nếu Colab khởi động lại runtime, các biến trong bộ nhớ như model, tokenizer, article, chunks sẽ mất. Khi đó chạy lại các ô thiết lập và dữ liệu theo đúng thứ tự.

Trong file code đính kèm có các ô tải lại riêng tokenizer/model. Đó là cách khôi phục sau runtime reset. Trong notebook gọn, chỉ cần một ô thiết lập model và tokenizer; không cần tải lặp nếu các biến đã tồn tại.

## 2. Ô 1 — Kiểm tra PyTorch và GPU

~~~python
import torch

print("Phiên bản PyTorch:", torch.__version__)
print("GPU có sẵn:", torch.cuda.is_available())

if torch.cuda.is_available():
    print("Tên GPU:", torch.cuda.get_device_name(0))
else:
    print("Đang sử dụng CPU")
~~~

- import torch: nạp thư viện PyTorch. Mô hình dùng PyTorch để tính toán.
- torch.__version__: xem phiên bản PyTorch.
- torch.cuda.is_available(): kiểm tra phiên Colab có GPU NVIDIA dùng được không. True là có GPU, False là dùng CPU.
- torch.cuda.get_device_name(0): lấy tên GPU số 0, ví dụ Tesla T4.
- if/else: rẽ nhánh theo điều kiện đúng hoặc sai.

Trong lần chạy đã gửi, Colab nhận GPU Tesla T4.

## 3. Ô 2 — Cài thư viện

~~~python
%pip install -q transformers sentencepiece accelerate
~~~

Đây là lệnh cài gói trong notebook, không phải câu lệnh Python thông thường.

- %pip: gọi pip trong đúng môi trường Colab hiện tại.
- -q: quiet, giảm thông báo; vì vậy ô có thể chạy xong nhưng không hiện nhiều chữ.
- transformers: thư viện Hugging Face để tải và chạy ViT5.
- sentencepiece: tách văn bản thành các đơn vị nhỏ mà tokenizer của ViT5 sử dụng.
- accelerate: hỗ trợ một số cách chạy model trên thiết bị; code hiện tại tự chuyển model/tensor bằng .to(device).

Dấu tích xanh báo ô chạy xong. Traceback hoặc ERROR nghĩa là có lỗi cần xử lý.

## 4. Ô 3 — Kiểm tra phiên bản thư viện

~~~python
import transformers
import sentencepiece
import accelerate

print("Transformers:", transformers.__version__)
print("SentencePiece:", sentencepiece.__version__)
print("Accelerate:", accelerate.__version__)
~~~

- import tên thư viện: nạp thư viện vào phiên hiện tại.
- __version__: thuộc tính hiển thị phiên bản.
- Nếu các phiên bản được in ra và không có lỗi import thì các thư viện đã sẵn sàng.

Các phiên bản đã thấy: Transformers 5.20.2, SentencePiece 0.2.2, Accelerate 1.15.0.

## 5. Ô 4 — Tải tokenizer và mô hình

Đây là ô thiết lập chính. Chạy sau bước cài thư viện; chạy lại nếu runtime bị reset.

~~~python
import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

model_name = "NishiKyen/vit5-vietnamese-news"

tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSeq2SeqLM.from_pretrained(model_name)

device = "cuda" if torch.cuda.is_available() else "cpu"
model = model.to(device)
model.eval()

print("Đã tải mô hình thành công!")
print("Thiết bị đang sử dụng:", device)
~~~

Giải thích:

- from transformers import ...: lấy những lớp cần dùng ra để gọi trực tiếp.
- AutoTokenizer: tự chọn bộ tokenizer tương thích với cấu hình model.
- AutoModelForSeq2SeqLM: tự chọn kiến trúc cho tác vụ sequence-to-sequence, tức nhận chuỗi đầu vào và sinh chuỗi đầu ra. Tóm tắt thuộc loại tác vụ này.
- model_name: tên model trên Hugging Face Hub.
- from_pretrained(...): tải cấu hình, tokenizer hoặc trọng số đã huấn luyện trước.
- tokenizer: chuyển chữ thành token ID để model xử lý; cũng chuyển token ID về chữ ở bước decode.
- model: mạng ViT5 đã tải.
- device: thiết bị đang dùng; cuda là GPU NVIDIA, cpu là CPU.
- .to(device): chuyển model sang thiết bị tương ứng.
- .eval(): đặt model ở chế độ suy luận, không phải huấn luyện.

Cảnh báo HF Hub về unauthenticated request chỉ nói chưa đăng nhập. Model công khai vẫn có thể tải nếu không xuất hiện lỗi tải.

## 6. Ô 5 — Nhập bài tin

~~~python
article = """
Dán nội dung bài tin tiếng Việt vào đây.
Giữ dòng trống giữa các đoạn.
Bỏ quảng cáo, bình luận và chú thích ảnh không thuộc phần bài viết.
"""

print(article)
~~~

- article là biến chứa văn bản đầu vào.
- Ba dấu nháy kép cho phép chuỗi có nhiều dòng.
- print(article) chỉ in lại văn bản để kiểm tra; chưa gọi AI.
- Đổi bài thì chạy lại ô này và chạy lại các bước sau.

## 7. Ô 5 — Kiểm thử nhanh trực tiếp với bài ngắn

Trong notebook ban đầu, trước khi dùng bài VnExpress dài, ta thử sinh tóm tắt trực tiếp cho bài mẫu ngắn. Chỉ dùng cách này khi bài vừa giới hạn đầu vào.

~~~python
import time
import torch

inputs = tokenizer(
    article,
    max_length=1024,
    truncation=True,
    return_tensors="pt"
)
inputs = {key: value.to(device) for key, value in inputs.items()}

start_time = time.time()

with torch.no_grad():
    outputs = model.generate(
        **inputs,
        max_new_tokens=160,
        num_beams=4,
        repetition_penalty=2.5,
        no_repeat_ngram_size=3,
        early_stopping=True
    )

summary = tokenizer.decode(outputs[0], skip_special_tokens=True)
elapsed_time = time.time() - start_time

print("BẢN TÓM TẮT:")
print(summary)
print("Thời gian tạo:", round(elapsed_time, 2), "giây")
~~~

Ô này vừa mã hóa bài, vừa gọi model, rồi in bản tóm tắt. Khi article dài 1.738 token mà max_length là 1.024, nó chỉ tóm tắt phần được giữ lại sau khi cắt. Vì vậy không dùng ô tóm tắt trực tiếp để tuyên bố đã xử lý toàn bài; với bài dài hãy dùng các ô chia chunk và tổng hợp phía sau.

## 8. Ô 6 — Đếm token

~~~python
token_count = len(tokenizer.encode(article, add_special_tokens=True))

print("Số token của bài:", token_count)

if token_count <= 1024:
    print("Bài nằm trong giới hạn hiện tại.")
else:
    print("Bài vượt giới hạn 1024 token; hiện tại sẽ bị cắt bớt.")
~~~

- tokenizer.encode(...): mã hóa văn bản thành danh sách token ID.
- add_special_tokens=True: thêm token đặc biệt cần thiết cho mô hình.
- len(...): đếm phần tử trong danh sách.
- Token không bằng từ hoặc ký tự; một từ có thể thành nhiều token.

Bài VnExpress đã đếm được 1.738 token. Notebook đặt max_length=1024, truncation=True nên phần vượt quá sẽ bị cắt. Model card nêu cấu hình đầu vào 1.280 token; 1.280 vẫn nhỏ hơn 1.738, vì vậy bài này cần chia nhỏ.

## 9. Ô 7 — Chia văn bản dài thành chunks

~~~python
CHUNK_LIMIT = 800

paragraphs = [
    paragraph.strip()
    for paragraph in article.split("\n\n")
    if paragraph.strip()
]

chunks = []
current_paragraphs = []

for paragraph in paragraphs:
    candidate = "\n\n".join(current_paragraphs + [paragraph])
    token_count = len(tokenizer.encode(candidate, add_special_tokens=True))

    if token_count <= CHUNK_LIMIT:
        current_paragraphs.append(paragraph)
    else:
        if current_paragraphs:
            chunks.append("\n\n".join(current_paragraphs))

        current_paragraphs = [paragraph]

if current_paragraphs:
    chunks.append("\n\n".join(current_paragraphs))

print("Số phần:", len(chunks))

for index, chunk in enumerate(chunks, start=1):
    count = len(tokenizer.encode(chunk, add_special_tokens=True))
    print(f"Phần {index}: {count} token")
~~~

- Chunk: một phần nhỏ của tài liệu dài.
- CHUNK_LIMIT=800: mục tiêu giới hạn mỗi phần ở 800 token để chừa khoảng trống.
- split("\n\n"): tách văn bản ở dòng trống, thường là ranh giới giữa đoạn.
- strip(): bỏ khoảng trắng thừa đầu/cuối.
- paragraphs: danh sách đoạn văn.
- chunks: danh sách các phần sau khi gom.
- current_paragraphs: các đoạn đang được gom vào phần hiện tại.
- candidate: phần hiện tại cộng thêm đoạn kế tiếp, dùng để thử đếm token.
- join(...): nối các đoạn, giữ dòng trống ở giữa.
- enumerate(..., start=1): lặp và đánh số từ 1.

Kết quả thử: 3 phần, lần lượt 744, 704, 292 token.

Giới hạn: nếu một đoạn riêng lẻ dài trên 800 token, code này vẫn có thể tạo chunk quá dài. Bài thử hiện tại không gặp trường hợp đó. Với bài khác, phải kiểm tra số token từng chunk; đoạn đơn lẻ quá dài cần tiếp tục chia theo câu.

## 10. Ô 8 — Tóm tắt từng phần

~~~python
import time
import torch

device = next(model.parameters()).device
model.eval()

chunk_summaries = []

for index, chunk in enumerate(chunks, start=1):
    chunk_inputs = tokenizer(
        chunk,
        max_length=1024,
        truncation=True,
        return_tensors="pt"
    )
    chunk_inputs = {
        key: value.to(device)
        for key, value in chunk_inputs.items()
    }

    start_time = time.time()

    with torch.no_grad():
        outputs = model.generate(
            **chunk_inputs,
            max_new_tokens=160,
            num_beams=4,
            repetition_penalty=2.5,
            no_repeat_ngram_size=3,
            early_stopping=True
        )

    part_summary = tokenizer.decode(
        outputs[0],
        skip_special_tokens=True
    )
    chunk_summaries.append(part_summary)

    elapsed = time.time() - start_time
    print(f"--- Tóm tắt phần {index} ---")
    print(part_summary)
    print("Thời gian:", round(elapsed, 2), "giây\n")
~~~

Giải thích các dòng quan trọng:

- import time: nạp công cụ đo thời gian.
- next(model.parameters()).device: lấy thiết bị đang chứa model để đặt tensor đầu vào cùng chỗ.
- chunk_summaries=[]: danh sách rỗng sẽ chứa các kết quả từng phần.
- tokenizer(chunk,...): biến chunk thành đầu vào số cho model.
- max_length=1024: giới hạn đầu vào của lần gọi này.
- truncation=True: cắt token vượt max_length; nếu xảy ra, một phần nội dung bị mất.
- return_tensors="pt": yêu cầu kết quả ở dạng tensor PyTorch.
- .items(): duyệt từng cặp khóa/giá trị trong dictionary đầu vào.
- .to(device): chuyển dữ liệu sang GPU hoặc CPU.
- time.time(): lấy mốc thời gian.
- torch.no_grad(): tắt tính gradient. Gradient dùng khi huấn luyện; suy luận không cần nên tiết kiệm bộ nhớ.
- model.generate(...): yêu cầu model sinh văn bản.
- max_new_tokens=160: giới hạn token đầu ra mới; khác giới hạn max_length của đầu vào.
- num_beams=4: beam search giữ tối đa bốn phương án khi tìm câu đầu ra, không phải chạy bốn model.
- repetition_penalty=2.5: giảm xu hướng lặp.
- no_repeat_ngram_size=3: hạn chế lặp chuỗi ba token liền nhau.
- early_stopping=True: dừng tìm kiếm khi các phương án đã hoàn tất.
- outputs[0]: lấy chuỗi kết quả đầu tiên.
- tokenizer.decode(...): đổi token ID về chữ.
- skip_special_tokens=True: bỏ token điều khiển khỏi phần chữ hiển thị.
- append(...): thêm bản tóm tắt vào danh sách để dùng ở bước kế.
- round(elapsed, 2): làm tròn thời gian đến hai chữ số thập phân.

Ba phần mất 2,99 + 3,13 + 2,45 giây, tổng khoảng 8,57 giây. Thời gian GPU có thể bị ảnh hưởng bởi khởi tạo GPU; nếu cần đo chính xác, đồng bộ GPU trước và sau khi đo.

## 11. Ô 9 — Tổng hợp bản tóm tắt

~~~python
combined_text = "\n\n".join(chunk_summaries)

device = next(model.parameters()).device

final_inputs = tokenizer(
    combined_text,
    max_length=1024,
    truncation=True,
    return_tensors="pt"
)
final_inputs = {
    key: value.to(device)
    for key, value in final_inputs.items()
}

with torch.no_grad():
    final_outputs = model.generate(
        **final_inputs,
        max_new_tokens=160,
        num_beams=4,
        repetition_penalty=2.5,
        no_repeat_ngram_size=3,
        early_stopping=True
    )

final_summary = tokenizer.decode(
    final_outputs[0],
    skip_special_tokens=True
)

print("BẢN TÓM TẮT TỔNG HỢP:")
print(final_summary)
~~~

- combined_text: nối các bản tóm tắt từng phần.
- final_inputs: mã hóa các bản tóm tắt nhỏ để đưa vào ViT5 lần nữa.
- final_outputs: kết quả sinh từ lượt tổng hợp.
- final_summary: bản cuối.
- Cách này gọi là map-reduce: map là tóm tắt từng chunk; reduce là tổng hợp các bản tóm tắt nhỏ.

Lượt tổng hợp không tự sửa lỗi trong chunk. Nếu bản nhỏ sai, lỗi có thể được giữ lại hoặc nặng hơn.

## 12. Thuật ngữ quan trọng

| Thuật ngữ | Giải thích |
|---|---|
| PyTorch / torch | Nền tảng tính toán và chạy mô hình AI. |
| GPU | Bộ xử lý tính toán song song, thường giúp chạy mô hình nhanh hơn CPU. |
| CUDA | Công nghệ cho phép chương trình sử dụng GPU NVIDIA. |
| Hugging Face | Nền tảng lưu trữ/chia sẻ mô hình và bộ công cụ NLP. |
| Transformers | Thư viện Hugging Face để tải tokenizer và mô hình Transformer. |
| SentencePiece | Cách tách văn bản thành các đơn vị nhỏ để tokenizer xử lý. |
| Accelerate | Thư viện hỗ trợ cấu hình chạy mô hình; hiện code cũng tự đặt thiết bị bằng .to(device). |
| ViT5 | Mô hình kiểu T5 được huấn luyện cho tiếng Việt; model đang thử được fine-tune cho tin tức. |
| Tokenizer | Bộ biến văn bản thành token ID và biến kết quả token trở lại thành chữ. |
| Token | Đơn vị văn bản của tokenizer, không nhất thiết là một từ. |
| Tensor | Mảng số nhiều chiều mà PyTorch tính toán trên CPU/GPU. |
| Seq2Seq | Mô hình nhận một chuỗi và sinh một chuỗi khác, như tóm tắt hoặc dịch. |
| Weights/trọng số | Các con số đã học khi huấn luyện, tạo nên hành vi của mô hình. |
| Inference/suy luận | Dùng mô hình đã huấn luyện để tạo kết quả; không cập nhật trọng số. |
| Truncation | Cắt văn bản vượt giới hạn token. |
| Beam search | Cách giữ một số phương án sinh văn bản để chọn phương án tốt hơn theo điểm của model. |
| Hallucination | Mô hình sinh thông tin nghe hợp lý nhưng nguồn không hỗ trợ. |
| Runtime | Phiên máy tính chạy notebook; reset sẽ xóa biến trong bộ nhớ. |
| NameError | Lỗi Python không tìm thấy biến, thường do chưa chạy ô tạo biến hoặc runtime bị reset. |

## 13. Lỗi đã gặp

- NameError với tokenizer: chạy lại ô thiết lập ở mục 5.
- NameError với model: chạy lại ô thiết lập ở mục 5.
- NameError với device: tạo lại device bằng cuda nếu GPU có sẵn, nếu không thì cpu.
- Cảnh báo unauthenticated từ Hugging Face: chỉ báo chưa đăng nhập; nếu model công khai tải thành công thì có thể tiếp tục.
- Bài vượt giới hạn: không kết luận model đã đọc toàn bài nếu dùng truncation=True; chia thành chunks và đếm token từng phần.

## 14. Kết quả và kết luận thử nghiệm

Bài VnExpress có 1.738 token; notebook chia thành 3 chunk 744, 704, 292 token. ViT5 đã tóm tắt từng phần và tổng hợp được một bản cuối. Tuy nhiên, đầu ra nhầm “thu ngân sách” thành “thu nhập”, bỏ số liệu quan trọng và thêm ý không được bài gốc hỗ trợ.

Kết luận hiện tại: quy trình chạy được về kỹ thuật, nhưng chất lượng nội dung chưa đủ tin cậy để dùng nguyên trạng. Một bài thử không đủ kết luận cho mọi tin tức; cần lưu nhật ký và đánh giá thêm các bài khác, luôn so tên riêng, ngày tháng, số liệu và ý chính với nguồn.

## 15. Những việc chưa làm

- Notebook hiện nhận văn bản dán vào, chưa tự lấy nội dung từ URL.
- Chưa xử lý PDF. Với PDF có chữ chọn được, có thể trích xuất theo trang bằng PyMuPDF; PDF scan cần OCR. Cần giữ số trang và kiểm tra thứ tự văn bản trích xuất.
- Chưa xây website, FastAPI hoặc cơ sở dữ liệu. Đây là các giai đoạn sau.
- Không đưa API key hoặc mật khẩu vào notebook công khai.

---

# Phần bổ sung — Giải thích notebook thử nghiệm ba bài báo

Phần này giải thích các cell bạn mới gửi, đặc biệt là quy trình thử ba bài có độ dài khác nhau. Mục tiêu là hiểu từng biến và lệnh, không chỉ sao chép code.

## A. Những cell tải lại model/tokenizer

Trong notebook có một cell tải cả tokenizer và model, sau đó lại có cell tải riêng tokenizer và cell tải riêng model. Các cell riêng này được dùng để khôi phục biến sau khi Colab mất runtime hoặc khi một biến chưa được tạo.

- Khi runtime còn hoạt động và đã có cả `tokenizer`, `model`, `device`, thường không cần chạy lại các cell tải riêng.
- Nếu runtime bị reset, các biến trong bộ nhớ mất. Khi ấy chạy lại cell cài thư viện nếu cần, rồi chạy cell tải tokenizer/model và các cell nhập dữ liệu.
- Không cần chạy lặp nhiều cell tải model liên tiếp. Việc đó có thể tải trọng số lại, tốn thời gian và VRAM.
- `model.eval()` đặt model vào chế độ sử dụng để dự đoán/tạo tóm tắt. Đây không phải lệnh huấn luyện.

Trong những cell có đoạn:

~~~python
from transformers import AutoTokenizer

model_name = "NishiKyen/vit5-vietnamese-news"
tokenizer = AutoTokenizer.from_pretrained(model_name)
~~~

`from ... import ...` lấy một tên cụ thể từ thư viện để dùng. `model_name` là chuỗi tên mô hình trên Hugging Face. `from_pretrained` đọc cấu hình và tải thành phần đã được huấn luyện trước. Gán bằng dấu `=` lưu kết quả vào biến `tokenizer`.

## B. Cell nhập ba bài thử nghiệm

Mẫu rút gọn cấu trúc cell (không thay nội dung bài bằng dòng mẫu khi chạy thật):

~~~python
test_articles = {
    "Bài ngắn - Tiêu đề bài": {
        "url": "https://...",
        "text": """
Dán tiêu đề và nội dung bài báo vào đây.
"""
    },
    "Bài vừa - Tiêu đề bài": {
        "url": "https://...",
        "text": """
Dán nội dung bài vừa vào đây.
"""
    },
    "Bài dài - Tiêu đề bài": {
        "url": "https://...",
        "text": """
Dán nội dung bài dài vào đây.
"""
    }
}

print("Đã chuẩn bị", len(test_articles), "bài để thử nghiệm.")
~~~

`len(test_articles)` đếm số khóa ngoài, tức số bài trong bộ dữ liệu. `print(...)` in một thông báo để xác nhận cell khai báo đã chạy; thông báo này không có nghĩa là nội dung bài đã được tải từ các URL.


Dữ liệu có cấu trúc như sau:

~~~python
test_articles = {
    "Tên bài": {
        "url": "đường dẫn bài báo",
        "text": "nội dung bài báo"
    }
}
~~~

Giải thích từng phần:

- `test_articles`: tên biến chứa toàn bộ bộ dữ liệu thử nghiệm.
- `{ ... }`: tạo dictionary (từ điển), một cấu trúc lưu thông tin theo cặp khóa và giá trị.
- Khóa ngoài, chẳng hạn `"Bài ngắn - Facebook hoạt động chập chờn"`, là nhãn để nhận biết bài trong kết quả in ra.
- Giá trị của mỗi khóa ngoài lại là một dictionary nhỏ có hai khóa: `"url"` và `"text"`.
- `"url"` lưu đường dẫn để ghi nguồn/đối chiếu. **Code hiện tại không tự truy cập URL và không tải bài báo từ web.** Nội dung phải được dán vào `"text"`.
- `"text"` chứa tiêu đề và phần thân bài. Nên bỏ quảng cáo, chú thích ảnh, tác giả và bài liên quan nếu chúng không thuộc nội dung cần tóm tắt.
- Ba dấu nháy `""" ... """` tạo chuỗi nhiều dòng. Các dòng trống được giữ lại, nên có thể dùng để ngăn cách các đoạn văn.
- Dấu phẩy sau mỗi mục trong dictionary dùng để phân cách các mục.

Nếu thay nội dung bài, hãy chạy lại cell khai báo `test_articles`; nếu không, các cell sau vẫn có thể dùng giá trị cũ còn trong runtime.

## C. Cell đếm token cho từng bài

Đây là cell đầy đủ dùng sau khi đã khai báo `test_articles`:

~~~python
for ten_bai, du_lieu in test_articles.items():
    noi_dung = du_lieu["text"]

    so_token = len(
        tokenizer.encode(noi_dung, add_special_tokens=True)
    )

    print(ten_bai)
    print("Số token:", so_token)
    print("Nguồn:", du_lieu["url"])
    print("-" * 50)
~~~


Giải thích:

- `for ... in ...:` lặp qua từng bài trong bộ dữ liệu.
- `.items()` lấy từng cặp gồm khóa và giá trị. Ở đây `ten_bai` nhận tên bài, `du_lieu` nhận dictionary con chứa URL và nội dung.
- `du_lieu["text"]` lấy nội dung bài. Dấu ngoặc vuông dùng để truy cập giá trị theo khóa.
- `tokenizer.encode(...)` đổi chữ thành danh sách ID token.
- `add_special_tokens=True` yêu cầu thêm token đặc biệt cần thiết cho cách mã hóa của model.
- `len(...)` đếm số phần tử của danh sách token.
- `print(...)` hiển thị kết quả.
- `"-" * 50` tạo một hàng gồm 50 dấu gạch ngang để phân cách kết quả. Trong Python, nhân một chuỗi với số nguyên sẽ lặp chuỗi đó.

Số đếm trong ảnh của bạn là 937, 1.174 và 2.970 token. Nhãn “ngắn/vừa/dài” chỉ để phân loại tương đối trong bộ thử này; bài được gọi là ngắn vẫn có thể dài so với giới hạn chunk 800 token.

## D. Cell chia bài thành chunks

### D1. Thiết lập giới hạn và tạo hàm

~~~python
CHUNK_LIMIT = 800

def chia_bai_thanh_chunks(noi_dung, tokenizer, chunk_limit):
    paragraphs = [
        doan.strip()
        for doan in noi_dung.split("\n\n")
        if doan.strip()
    ]

    chunks = []
    cac_doan_hien_tai = []

    for doan in paragraphs:
        noi_dung_thu = "\n\n".join(cac_doan_hien_tai + [doan])
        so_token = len(tokenizer.encode(
            noi_dung_thu,
            add_special_tokens=True
        ))

        if so_token <= chunk_limit:
            cac_doan_hien_tai.append(doan)
        else:
            if cac_doan_hien_tai:
                chunks.append("\n\n".join(cac_doan_hien_tai))

            cac_doan_hien_tai = [doan]

    if cac_doan_hien_tai:
        chunks.append("\n\n".join(cac_doan_hien_tai))

    return chunks
~~~

Giải thích từng lệnh:

- `CHUNK_LIMIT = 800`: đặt giới hạn mục tiêu mỗi phần. Việc chọn 800 thay vì dùng hết 1.024 token tạo khoảng trống cho token đặc biệt và giảm nguy cơ vượt giới hạn đầu vào.
- `def`: bắt đầu định nghĩa một hàm. Hàm là đoạn code có tên, có thể gọi lại.
- `chia_bai_thanh_chunks`: tên hàm; tên hàm tự đặt bằng tiếng Việt không dấu để tránh vấn đề ký tự.
- Trong ngoặc là các tham số hàm: `noi_dung` là văn bản, `tokenizer` dùng để đếm token, `chunk_limit` là giới hạn.
- `noi_dung.split("\n\n")`: cắt văn bản tại hai ký tự xuống dòng liên tiếp; thường chúng ngăn cách các đoạn văn.
- `.strip()`: bỏ khoảng trắng/xuống dòng thừa ở đầu và cuối đoạn.
- `[giá trị for ... in ... if ...]`: list comprehension, cách ngắn để tạo danh sách mới bằng cách lặp và lọc.
- `if doan.strip()`: chỉ giữ đoạn không rỗng.
- `chunks = []`: danh sách kết quả các phần đã hoàn tất.
- `cac_doan_hien_tai = []`: các đoạn đang gom thành phần hiện tại.
- `cac_doan_hien_tai + [doan]`: tạo danh sách tạm gồm các đoạn hiện tại cộng đoạn đang xét; dấu `+` nối hai danh sách.
- `"\n\n".join(...)`: nối các đoạn bằng một dòng trống, giữ ranh giới đoạn văn.
- `noi_dung_thu`: nội dung tạm để thử tính token nếu thêm đoạn tiếp theo.
- `if so_token <= chunk_limit`: nếu số token không vượt ngưỡng, thêm đoạn vào phần đang gom.
- `else`: chạy khi điều kiện `if` sai, tức khi đoạn mới làm nội dung thử vượt ngưỡng.
- `if cac_doan_hien_tai`: kiểm tra phần hiện tại có đoạn nào không; tránh thêm một phần rỗng.
- `chunks.append(...)`: thêm một chunk đã gom xong vào danh sách.
- `cac_doan_hien_tai = [doan]`: bắt đầu phần mới bằng đoạn đang xét.
- Khối `if cac_doan_hien_tai` sau vòng lặp thêm phần cuối cùng, vì phần cuối không có đoạn kế tiếp để kích hoạt nhánh `else`.
- `return chunks`: trả danh sách phần về nơi gọi hàm.

**Giới hạn của hàm hiện tại:** nếu một đoạn văn đơn lẻ tự nó dài hơn 800 token, hàm vẫn đưa nguyên đoạn đó vào một chunk. Vì vậy luôn kiểm tra token của từng phần. Nếu có phần vượt 800, cần chia tiếp đoạn dài theo câu hoặc xử lý riêng.

### D2. Gọi hàm cho từng bài và in kết quả

~~~python
chunks_theo_bai = {}

for ten_bai, du_lieu in test_articles.items():
    chunks = chia_bai_thanh_chunks(
        du_lieu["text"],
        tokenizer,
        CHUNK_LIMIT
    )

    chunks_theo_bai[ten_bai] = chunks

    print(ten_bai)
    print("Số phần:", len(chunks))

    for i, chunk in enumerate(chunks, start=1):
        so_token = len(tokenizer.encode(
            chunk,
            add_special_tokens=True
        ))
        print(f"  Phần {i}: {so_token} token")

    print("-" * 50)
~~~

- `chunks_theo_bai = {}` tạo dictionary rỗng. Sau đó mỗi tên bài ánh xạ tới danh sách chunks của bài đó.
- Gọi hàm bằng `chia_bai_thanh_chunks(...)`; ba đối số lần lượt là văn bản, tokenizer và giới hạn.
- `chunks_theo_bai[ten_bai] = chunks` lưu kết quả vào dictionary theo tên bài.
- `len(chunks)` đếm số phần.
- `enumerate(chunks, start=1)` lặp qua chunks đồng thời tạo số thứ tự bắt đầu từ 1.
- `f"...{biến}..."` là f-string: chèn giá trị biến vào trong chuỗi tại vị trí `{}`.

Ở lần chạy trước khi xóa tên tác giả, một chunk 18 token chỉ chứa byline (dòng tên tác giả). Sau khi bạn xóa byline và chạy lại cell nhập bài cùng cell chia bài, bài dài còn 4 phần. Nội dung bài thật ở chunk cuối phải được giữ lại; chỉ bỏ dòng tác giả riêng.

## E. Cell tóm tắt từng chunk của từng bài

~~~python
import time
import torch

summaries_theo_bai = {}

for ten_bai, cac_chunks in chunks_theo_bai.items():
    print(f"\n===== {ten_bai} =====")
    summaries = []

    for i, chunk in enumerate(cac_chunks, start=1):
        inputs = tokenizer(
            chunk,
            max_length=1024,
            truncation=True,
            return_tensors="pt"
        )
        inputs = {
            key: value.to(device)
            for key, value in inputs.items()
        }

        start_time = time.time()

        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=160,
                num_beams=4,
                repetition_penalty=2.5,
                no_repeat_ngram_size=3,
                early_stopping=True
            )

        summary = tokenizer.decode(
            outputs[0],
            skip_special_tokens=True
        )

        elapsed = time.time() - start_time
        summaries.append(summary)

        print(f"\n--- Phần {i}/{len(cac_chunks)} ---")
        print(summary)
        print("Thời gian:", round(elapsed, 2), "giây")

    summaries_theo_bai[ten_bai] = summaries
~~~

Giải thích phần lặp và lưu kết quả:

- `summaries_theo_bai = {}` tạo nơi lưu bản tóm tắt của tất cả bài.
- `.items()` duyệt tên bài và danh sách chunk tương ứng trong `chunks_theo_bai`.
- `summaries = []` tạo danh sách tóm tắt riêng cho bài hiện tại.
- Vòng `for i, chunk in enumerate(...)` xử lý từng phần một.
- `inputs = tokenizer(...)` mã hóa chunk thành tensor đầu vào. `max_length=1024` là giới hạn đầu vào của lần gọi model; `truncation=True` cho phép cắt nếu vượt giới hạn; `return_tensors="pt"` yêu cầu tensor PyTorch.
- Dictionary comprehension `{key: value.to(device) ...}` chuyển tất cả tensor (ví dụ `input_ids`, `attention_mask`) sang cùng thiết bị với model.
- `start_time = time.time()` lưu thời điểm bắt đầu để đo thời gian.
- `with torch.no_grad():` chạy suy luận mà không lưu gradient, giúp tiết kiệm bộ nhớ.
- `model.generate(...)` sinh tóm tắt. `**inputs` mở dictionary thành các đối số có tên tương ứng, tương tự truyền riêng `input_ids=...` và `attention_mask=...`.
- `max_new_tokens=160` giới hạn số token mới mỗi chunk được phép sinh; không phải giới hạn đầu vào.
- `num_beams=4` dùng beam search với bốn nhánh tìm kiếm.
- `repetition_penalty=2.5` giảm khả năng lặp; không bảo đảm hết lặp hoặc hết bịa.
- `no_repeat_ngram_size=3` ngăn lặp chính xác một chuỗi ba token liền nhau.
- `early_stopping=True` cho beam search dừng khi các nhánh đã hoàn tất.
- `tokenizer.decode(outputs[0], skip_special_tokens=True)` chuyển token ID của kết quả đầu tiên thành chữ và bỏ token điều khiển.
- `elapsed = time.time() - start_time` tính thời gian đã trôi qua.
- `summaries.append(summary)` giữ bản tóm tắt để dùng ở bước tổng hợp.
- Sau khi xong một bài, `summaries_theo_bai[ten_bai] = summaries` lưu danh sách đó theo tên bài.

### Lệnh Python cần hiểu trong cell này

| Cú pháp | Ý nghĩa |
|---|---|
| `import time` | Nạp thư viện chuẩn Python để đo thời gian. |
| `import torch` | Nạp PyTorch để dùng model/tensor và `no_grad`. |
| `for x in danh_sach:` | Chạy khối lệnh một lần cho mỗi phần tử. |
| `with ...:` | Chạy khối lệnh trong một chế độ/ngữ cảnh được quản lý; ở đây là tắt gradient. |
| `[]` | Tạo list rỗng hoặc truy cập phần tử theo chỉ số. |
| `{}` | Tạo dictionary; trong comprehension tạo dictionary mới. |
| `=` | Gán giá trị cho biến. |
| `==`, `<=` | So sánh bằng hoặc nhỏ hơn/bằng; kết quả là True/False. |
| `:` | Mở đầu một khối lệnh sau `for`, `if`, `def`, `with`. |
| Thụt lề | Cho Python biết dòng nào thuộc bên trong khối lệnh. Các dòng cùng khối cần thụt lề nhất quán. |
| `\n` | Ký hiệu xuống dòng bên trong chuỗi. |
| `# ghi chú` | Comment cho người đọc; Python bỏ qua phần sau dấu `#` trên dòng đó. |
| `round(x, 2)` | Làm tròn số `x` đến hai chữ số thập phân. |
| `.append(x)` | Thêm `x` vào cuối list. |

## F. Cell tổng hợp các bản tóm tắt nhỏ

Luồng xử lý có hai lượt:

1. **Map:** ViT5 tóm tắt từng chunk và lưu trong `summaries_theo_bai`.
2. **Reduce:** nối các bản nhỏ, rồi gọi ViT5 thêm lần nữa để tạo tóm tắt cuối.

~~~python
tom_tat_tong_hop = {}

for ten_bai, cac_ban_tom_tat in summaries_theo_bai.items():
    noi_dung_can_tong_hop = "\n".join(cac_ban_tom_tat)

    so_token = len(tokenizer.encode(
        noi_dung_can_tong_hop,
        add_special_tokens=True
    ))

    inputs = tokenizer(
        noi_dung_can_tong_hop,
        max_length=1024,
        truncation=True,
        return_tensors="pt"
    )
    inputs = {key: value.to(device) for key, value in inputs.items()}

    bat_dau = time.time()

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=160,
            num_beams=4,
            repetition_penalty=2.5,
            no_repeat_ngram_size=3,
            early_stopping=True
        )

    ban_tom_tat = tokenizer.decode(
        outputs[0],
        skip_special_tokens=True
    )

    thoi_gian = time.time() - bat_dau
    tom_tat_tong_hop[ten_bai] = ban_tom_tat

    print(f"\n===== {ten_bai} =====")
    print("Token đầu vào tổng hợp:", so_token)
    print("BẢN TÓM TẮT CUỐI:")
    print(ban_tom_tat)
    print("Thời gian:", round(thoi_gian, 2), "giây")
~~~

- `"\n".join(cac_ban_tom_tat)` nối các tóm tắt nhỏ bằng xuống dòng.
- Đếm token ở đây để biết chuỗi đem đi tổng hợp dài bao nhiêu.
- Tokenizer và `model.generate` ở bước này hoạt động giống bước tóm tắt chunk, nhưng đầu vào là các bản tóm tắt nhỏ.
- `tom_tat_tong_hop[ten_bai] = ban_tom_tat` lưu bản cuối để truy xuất sau.
- Vì lượt tổng hợp nhận các bản tóm tắt chứ không phải bài gốc, lỗi/thiếu sót ở lượt đầu có thể được truyền tiếp hoặc biến đổi. Tổng hợp lần hai không phải cơ chế kiểm chứng sự thật.

## G. Thử tăng giới hạn bản cuối lên 220 token

Cell thử nghiệm cho bài dài tái sử dụng `summaries_theo_bai[ten_bai_dai]`, do đó không cần chạy lại từng chunk. Phải bảo đảm cell tóm tắt chunk đã chạy và biến `summaries_theo_bai` vẫn tồn tại.

~~~python
ten_bai_dai = "Bài dài - Giới công nghệ chia phe vì AI"
noi_dung_can_tong_hop = "\n".join(
    summaries_theo_bai[ten_bai_dai]
)

inputs = tokenizer(
    noi_dung_can_tong_hop,
    max_length=1024,
    truncation=True,
    return_tensors="pt"
)
inputs = {key: value.to(device) for key, value in inputs.items()}

with torch.no_grad():
    outputs = model.generate(
        **inputs,
        max_new_tokens=220,
        num_beams=4,
        repetition_penalty=2.5,
        no_repeat_ngram_size=3,
        early_stopping=True
    )

tom_tat_bai_dai_v2 = tokenizer.decode(
    outputs[0],
    skip_special_tokens=True
)

print("BẢN TÓM TẮT BÀI DÀI - THỬ GIỚI HẠN 220 TOKEN:")
print(tom_tat_bai_dai_v2)
~~~

- `ten_bai_dai` lưu chính xác khóa dùng để tra bài trong dictionary.
- `summaries_theo_bai[ten_bai_dai]` lấy danh sách các tóm tắt chunk của bài dài.
- `_v2` trong tên `tom_tat_bai_dai_v2` được dùng để phân biệt phiên bản mới với kết quả trước; tên biến là do người viết đặt.
- Thay `max_new_tokens=160` bằng `220` cho phép lượt tổng hợp tạo dài hơn. Trong thử nghiệm của bạn câu cuối đã trọn hơn, nhưng các lỗi sự thật vẫn còn.
- Tăng token đầu ra có thể tránh cắt câu, nhưng không tự sửa sai tên riêng, sai lập luận hoặc nội dung bịa.

### Vì sao đếm lại được 236 token dù đặt `max_new_tokens=220`?

Có hai phép đếm khác nhau:

1. `generate` giới hạn số token ID nó sinh theo thiết lập `max_new_tokens`.
2. `tokenizer.encode(tom_tat_bai_dai_v2, add_special_tokens=False)` mã hóa lại **văn bản sau khi đã decode**.

Decode rồi encode lại không phải lúc nào cũng trả về đúng nguyên số token ban đầu, vì xử lý dấu cách, chuẩn hóa chữ và token đặc biệt. Do đó kết quả 236 là độ dài khi mã hóa lại văn bản; nó không chứng minh rằng `generate` đã sinh vượt giới hạn. `len(tom_tat_bai_dai_v2)` đếm ký tự Python; `len(tom_tat_bai_dai_v2.split())` đếm cụm phân cách bằng khoảng trắng. Hai số đó cũng không đồng nghĩa với số từ tiếng Việt theo ngữ nghĩa.

## H. Đánh giá chất lượng đầu ra

Sau khi chạy tóm tắt, so sánh với bài gốc bằng cách kiểm tra:

1. **Đúng sự kiện:** bản tóm tắt có nói đúng sự việc chính không?
2. **Tên riêng:** tên người, tổ chức, địa điểm có chính xác không?
3. **Số liệu và thời gian:** có giữ đúng số, ngày tháng, đơn vị không?
4. **Độ bao phủ:** ý quan trọng nào trong bài gốc bị bỏ sót?
5. **Thông tin thêm:** có câu nào không tìm được căn cứ trong bài gốc?
6. **Độ hoàn chỉnh:** có bị lặp hoặc kết thúc giữa câu không?

Kết quả thử nghiệm ba bài đã cho thấy ViT5 chạy được quy trình, nhưng chất lượng chưa đáng tin để sử dụng nguyên trạng. Các lỗi đã quan sát:

- Bài Facebook: bản tóm tắt lặp ý về lỗi kỹ thuật và mô tả chung rằng người dùng không truy cập được, trong khi bài nêu chi tiết bảng tin mới không tải, Messenger không bị ảnh hưởng và hoạt động kinh doanh bị gián đoạn.
- Bài bán hàng trực tuyến: tên `Bùi Thị Kim Tuyên` bị đổi thành `Phạm Thị Kim Tuyên`; bản tóm tắt cũng gộp sai nội dung cáo buộc và thêm ý “gây phẫn nộ”.
- Bài tranh luận AI: tên `Jacob Coxon` bị viết sai; có câu đảo ngược ý bài về việc làm chậm tốc độ phát triển AI; bản đầu tiên bị cắt giữa câu ở giới hạn 160 token. Tăng giới hạn lên 220 làm câu cuối trọn hơn, nhưng không sửa các ý sai.

Hãy ghi đây là **đánh giá sơ bộ**, không gọi là “đảm bảo không bịa”. Giữ bài gốc cùng bản tóm tắt khi đánh giá để người đọc có thể kiểm tra.

## I. Thứ tự chạy cho notebook thử ba bài hiện tại

Nếu runtime đang hoạt động và model/tokenizer đã có trong bộ nhớ, chạy theo thứ tự:

1. Cell khai báo `test_articles` (nếu đã sửa nội dung bài, chạy lại cell này).
2. Cell đếm token từng bài.
3. Cell định nghĩa `chia_bai_thanh_chunks` và tạo `chunks_theo_bai`.
4. Cell tóm tắt các chunk, tạo `summaries_theo_bai`.
5. Cell tổng hợp, tạo `tom_tat_tong_hop`.
6. Cell thử `max_new_tokens=220` cho bài dài, nếu muốn so sánh giới hạn đầu ra.
7. Đối chiếu tóm tắt với bài gốc và ghi lỗi vào bảng đánh giá.

Nếu Colab báo `NameError`, kiểm tra tên biến và chạy lại cell đã tạo biến đó. Nếu runtime bị reset, phải tải lại model/tokenizer rồi chạy lại cell nhập bài và các bước sau. Không chạy nhầm cell tạo một `article` đơn lẻ khi mục tiêu hiện tại là xử lý ba bài trong `test_articles`.

## J. Từ vựng và cú pháp bổ sung

| Tên | Giải thích đơn giản |
|---|---|
| Dictionary / dict | Từ điển Python lưu cặp khóa–giá trị, ví dụ tên bài ánh xạ tới URL và nội dung. |
| List | Danh sách có thứ tự, tạo bằng `[]`; dùng ở đây để giữ các chunk và bản tóm tắt. |
| Hàm | Khối code đặt tên bằng `def`, nhận dữ liệu và có thể trả kết quả bằng `return`. |
| Tham số | Tên dữ liệu nhận trong định nghĩa hàm, như `noi_dung`, `tokenizer`, `chunk_limit`. |
| Đối số | Giá trị cụ thể truyền vào lúc gọi hàm, như `du_lieu["text"]`. |
| Vòng lặp | `for` chạy lại một khối lệnh cho từng phần tử. |
| Nhánh điều kiện | `if/else` chọn khối lệnh theo điều kiện đúng/sai. |
| Index/chỉ số | Vị trí trong list; Python bắt đầu từ 0, nên `outputs[0]` là phần tử đầu tiên. |
| Key/khóa | Tên dùng để lấy giá trị trong dict, như `"text"` hoặc `"url"`. |
| Suy luận | Dùng model đã huấn luyện để tạo đầu ra; không phải cập nhật trọng số/huấn luyện. |
| Bản nền / baseline | Kết quả ban đầu để so sánh với các lần thử điều chỉnh sau. |
| Map-reduce | Chia tài liệu, xử lý từng phần (map), rồi ghép/tổng hợp các kết quả (reduce). |
