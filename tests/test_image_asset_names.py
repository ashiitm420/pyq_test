import io,fitz
from PIL import Image
from backend.visual_pdf import layout_document

def pdf(color):
    doc=fitz.open();p=doc.new_page()
    p.insert_text((40,60),'Q1. Look at the figure below and answer the question carefully.',fontsize=10)
    b=io.BytesIO();Image.new('RGB',(120,80),color).save(b,format='PNG');p.insert_image(fitz.Rect(40,80,200,190),stream=b.getvalue())
    return doc

def names(tmp,color):
    with pdf(color) as doc:return sorted(a['path'] for a in layout_document(doc,tmp,'samepdfsha123456',False)['assets'].values())

def test_image_names_are_content_addressed(tmp_path):
    a=names(tmp_path,'red');again=names(tmp_path,'red');b=names(tmp_path,'blue')
    assert a and a==again                      # stable: re-runs publish as already_present
    assert set(a).isdisjoint(b)                # different bytes never reuse an R2 key
    assert all((tmp_path/n).is_file() for n in a+b)
