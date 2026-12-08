"""Re-rendered answer-key PDFs: ✔/✖ before each option and a printed
"Correct Answer :" block that repeats the option id (seen in Term 3 2026 quiz PDFs)."""
from backend.automatic_parser import parse_document


TEXT = """Notations :
1.Options shown in green color and with ✔ icon are correct.
Number of Questions : 3
Question Number : 1 Question Id : 900001 Question Type : MCQ
Correct Marks : 5
Question Label : Multiple Choice Question
What is 2 + 2?
Options :
6406530000001. ✖ 3
6406530000002. ✔ 4
Correct Answer :
 6406530000002. 4

Question Number : 2 Question Id : 900002 Question Type : MSQ
Correct Marks : 5
Question Label : Multiple Select Question
Pick the even numbers.
Options :
6406530000003. ✔ 2
6406530000004. ✖ 3
6406530000005. ✔ 8
Correct Answer :
6406530000003. 2
6406530000005. 8

Question Id : 900010 Question Type : COMPREHENSION
Question Numbers : (3 to 3)
Question Label : Comprehension
A farm pays Rs 100 next year.
Based on the above data, answer the given subquestions.
Question Number : 3 Question Id : 900003 Question Type : MCQ
Correct Marks : 5
Question Label : Multiple Choice Question
What is the payoff?
Options :
6406530000006. ✔ Rs 100
6406530000007. ✖ Rs 50
Correct Answer :
6406530000006. Rs 100
"""


def layout(text=TEXT):
    return {'text': text, 'pages': [(0, len(text), 1)], 'assets': {}, 'indicators': {}, 'bold_ranges': [], 'warnings': []}


def test_icons_and_printed_key_give_clean_options_and_answers():
    qs, meta, issues = parse_document(layout())
    assert not issues and meta['declared_total_questions'] == 3
    q1, q2, q3 = qs
    assert q1['status'] == 'AVAILABLE' and q1['answers'] == ['6406530000002']
    assert [o['text'] for o in q1['options']] == ['3', '4']
    assert not any(w.startswith('DUPLICATE_OPTION_KEY') for w in q1['warnings'])
    assert q2['kind'] == 'MSQ' and sorted(q2['answers']) == ['6406530000003', '6406530000005'] and len(q2['options']) == 3
    assert q3['status'] == 'AVAILABLE' and q3['text'].startswith('A farm pays Rs 100') and q3['text'].endswith('What is the payoff?')
    assert q3['evidence']['answer_indicators']['6406530000006'][-1]['method'] == 'option_icon_text'


def test_icon_and_printed_key_disagreeing_hides_the_answer():
    bad = TEXT.replace('Correct Answer :\n 6406530000002. 4', 'Correct Answer :\n 6406530000001. 3')
    q1 = parse_document(layout(bad))[0][0]
    assert q1['answers'] is None and 'CONFLICTING_PRINTED_KEY' in q1['warnings']


OLD = """Question Number : 1 Question Id : 900101 Question Type : SA
Correct Marks : 3
Question Label : Short Answer Question
What value of a was used? Enter your answer correct to one decimal place.
Possible Answers :
0.79<sa_ans_sep>0.81
Question Number : 2 Question Id : 900102
Comprehension Read the passage below; the questions that follow are based on it.
A dataset has 4 points.
Based on the above data, answer the given subquestions.
Question Number : 3 Question Id : 900103 Question Type : SA
Correct Marks : 3
Question Label : Short Answer Question
Find the mean.
Possible Answers :
8
Question Number : 4 Question Id : 900104 Question Type : SA
Correct Marks : 2
Question Label : Short Answer Question
Find the variance.
Possible Answers :
2<sa_ans_sep>-2
"""


def test_unranged_comprehension_and_sa_ans_sep_keys():
    qs, meta, issues = parse_document(layout(OLD))
    assert not issues and [q['number'] for q in qs] == ['1', '3', '4']
    q1, q3, q4 = qs
    assert q1['answers'] == {'kind': 'range', 'raw': '0.79<sa_ans_sep>0.81', 'lower': '0.79', 'upper': '0.81', 'inclusive': True}
    for q in (q3, q4):
        assert q['status'] == 'AVAILABLE' and 'A dataset has 4 points.' in q['text'] and 'COMPREHENSION_RANGE_INFERRED' in q['warnings']
    assert q3['text'].endswith('Find the mean.') and q4['answers'] == {'kind': 'values', 'raw': '2<sa_ans_sep>-2', 'values': ['2', '-2']}
    from backend.numeric import numeric_correct
    assert numeric_correct('0.8', q1['answers']) and not numeric_correct('0.9', q1['answers'])
    assert numeric_correct('-2', q4['answers']) and not numeric_correct('0', q4['answers'])
