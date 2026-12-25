import json
import re
from pathlib import Path

from sqlalchemy import select, func
from app.db.session import SessionLocal
from app.models import Document

root = Path(r'D:\Download\BaiBao_CNTT_Them_1000_JCC')
corpus = json.loads((root / 'corpus_import.json').read_text(encoding='utf-8'))
marks = 'ˆ˘´¸˚ˇ˙˝˛˜'
bad = {}
for article in corpus['articles']:
    text = ' '.join(c.get('text', '') for c in article['chunks'])
    count = sum(text.count(c) for c in marks)
    legacy = len(re.findall(r'[\uf000-\uf8ff]', text))
    vni = len(re.findall(r'(?:thuy¸t|tªp|thuªt|to¡n|thæng|tr¶n|c¡c|b£ng|ngh¾|ph÷ìng|b¡o|d÷ li»u|dü li»u|nh©n|ng«n|h¼nh)', text, re.I))
    if (count >= 100 and count / max(1, len(text)) >= .02) or (legacy >= 20 and legacy / max(1, len(text)) >= .02) or vni >= 8:
        bad[article['metadata']['file_name']] = (count, legacy, len(text))

with SessionLocal() as db:
    docs = db.scalars(select(Document).where(Document.file_name.in_(list(bad)))).all()
    backup = []
    for d in docs:
        backup.append({'id': d.id, 'title': d.title, 'authors': d.authors, 'year': d.publication_year,
                       'source_url': d.source_url, 'doi': d.doi, 'file_name': d.file_name,
                       'created_at': str(d.created_at), 'quality_counts': bad[d.file_name],
                       'chunks': [{'index': c.chunk_index, 'page': c.page_number, 'text': c.text,
                                   'embedding_json': c.embedding_json} for c in d.chunks],
                       'analyses': [{'model': a.model_name, 'result': a.result_json} for a in d.analyses]})
    if not docs:
        print('No matching documents remain')
    else:
        import datetime
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        path = root / f'garbled_backup_{stamp}.json'
        path.write_text(json.dumps(backup, ensure_ascii=False), encoding='utf-8')
        for doc in docs:
            db.delete(doc)
        db.commit()
        print('Removed', len(docs), 'remaining', db.scalar(select(func.count(Document.id))), 'backup', path)
