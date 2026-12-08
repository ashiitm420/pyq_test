from backend.automatic_parser import dedupe_options


def test_identical_repeats_are_merged_without_warning():
    w=[]
    out=dedupe_options([{'key':'1','text':'Alpha'},{'key':'2','text':'Beta'},{'key':'1','text':' alpha '},{'key':'2','text':''}],w)
    assert out==[{'key':'1','text':'Alpha'},{'key':'2','text':'Beta'}] and w==[]


def test_empty_first_copy_takes_later_text():
    assert dedupe_options([{'key':'7','text':''},{'key':'7','text':'Gamma'}])==[{'key':'7','text':'Gamma'}]


def test_conflicting_repeats_are_flagged_not_crashing():
    w=[]
    out=dedupe_options([{'key':'9','text':'One'},{'key':'9','text':'Two'},{'key':'9','text':'Three'}],w)
    assert out==[{'key':'9','text':'One'}] and w==['DUPLICATE_OPTION_KEY:9']
