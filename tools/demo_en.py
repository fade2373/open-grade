"""英文演示卷的文字。build_demo.py --lang en 时用来替换中文的那一份，结构相同。"""

TITLE, SUBJECT = "Physics Quiz (Demo)", "Physics"
HAND = ["Caveat.ttf", "Kalam.ttf", "PatrickHand.ttf"]
NAME, CLASS = "Demo {:02d}", "9A"
RUBRIC = {"instruction": "Ignore spelling mistakes that do not change the physics. Take off 1 mark if a calculated result has no unit.", "questions": [
    {"id": "Choice", "title": "1–5 one answer, 6 several", "type": "choice", "points": [
        {"id": "1", "max": 2, "answer": "B"}, {"id": "2", "max": 2, "answer": "C"}, {"id": "3", "max": 2, "answer": "A"},
        {"id": "4", "max": 2, "answer": "D"}, {"id": "5", "max": 2, "answer": "B"}, {"id": "6", "max": 2, "levels": [0, 1, 2], "answer": "ACD"}]},
    {"id": "7", "title": "“Smoke” from an ice lolly", "type": "fill", "stem": "An ice lolly seems to give off white “smoke”. Water vapour in the air ____ into tiny droplets and ____ heat.", "points": [
        {"id": "7.1", "label": "(1)", "max": 2, "levels": [0, 2], "answer": "condenses", "criterion": "“Condenses” or “condensation” scores. “Freezes” does not"},
        {"id": "7.2", "label": "(2)", "max": 2, "levels": [0, 2], "answer": "releases", "criterion": "“Releases” or “gives out” scores"}]},
    {"id": "8", "title": "Plane mirror", "type": "fill", "stem": "Mia stands 2 m in front of a plane mirror. Her image is ____ m away from her. As she walks closer, the size of her image ____.", "points": [
        {"id": "8.1", "label": "(1)", "max": 2, "levels": [0, 2], "answer": "4", "criterion": "4 or 4 m"},
        {"id": "8.2", "label": "(2)", "max": 2, "levels": [0, 2], "answer": "stays the same", "criterion": "Any wording that means “does not change”"}]},
    {"id": "9", "title": "Reflection drawing", "type": "drawing", "stem": "A ray of light hits a plane mirror at O. Draw the normal and the reflected ray.", "points": [
        {"id": "9.1", "label": "(1)", "max": 2, "levels": [0, 1, 2], "criterion": "Angle of reflection equals angle of incidence 1, arrow on the reflected ray 1"},
        {"id": "9.2", "label": "(2)", "max": 1, "levels": [0, 1], "criterion": "Normal drawn as a dashed line at right angles to the mirror 1"}]},
    {"id": "10", "title": "Average speed", "type": "open", "stem": "A car travels 36 km in 0.5 h. Find its average speed. What is that in m/s?", "points": [
        {"id": "10.1", "label": "(1)", "max": 3, "levels": [0, 1, 2, 3], "answer": "v = s/t = 36 km / 0.5 h = 72 km/h", "criterion": "Formula 1, substitution 1, result with unit 1"},
        {"id": "10.2", "label": "(2)", "max": 2, "levels": [0, 1, 2], "answer": "20 m/s", "criterion": "Conversion shown 1, result with unit 1"}]},
    {"id": "11", "title": "Explain it", "type": "open", "stem": "Why do wet clothes dry faster in a windy place?", "points": [
        {"id": "11.1", "max": 4, "levels": [0, 2, 4], "answer": "Wind makes air move faster over the clothes, so the water evaporates faster",
         "criterion": "“Air moves faster” 2, “evaporates faster” 2. Only saying “there is wind” without evaporation scores 2"}]}]}

C7 = [("condenses", 2, {}), ("freezes", 0, {"B": ("ok", 2, "")}), ("evaporates", 0, {}), ("condences", 2, {"A": ("ok", 2, ""), "B": ("ok", 0, "")}), ("", 0, {})]
C72 = [("releases", 2, {}), ("absorbs", 0, {}), ("gives out", 2, {})]
C81 = [("4", 2, {}), ("2", 0, {}), ("4m", 2, {})]
C82 = [("stays the same", 2, {}), ("gets bigger", 0, {}), ("no change", 2, {"B": ("dispute", None, "The scheme says “stays the same”. Not sure other wordings count")})]
C11 = [(["Wind moves the air over the clothes faster,", "so the water evaporates more quickly"], 4, {}), (["Because it is windy they dry fast"], 2, {"B": ("ok", 0, "")}),
       (["The wind blows the water away"], 0, {"A": ("dispute", None, "Does “blows away” count as air moving? The scheme does not say")}), (["Air flows faster so evaporation is faster"], 4, {}),
       (["It is hotter so it evaporates fast"], 2, {"B": ("ok", 0, "")}), ([""], 0, {})]
DRAW = {"good": ("Dashed normal at right angles to the mirror, equal angles, arrow pointing away", 2, 1, {}),
        "noarrow": ("Normal and reflected ray drawn, no arrow on the reflected ray", 1, 1, {"A": ("ok", 2, "")}),
        "nonormal": ("Only the reflected ray, no normal", 2, 0, {}),
        "wrong": ("Reflected ray clearly too steep, angles not equal, with arrow", 1, 1, {"B": ("ok", 0, "")})}

T = {
    "head": "Physics Quiz · Answer Sheet", "sub": "32 marks    (OpenGrade demo. Questions and students are made up)",
    "who": [(115, "Name: ______________"), (520, "Class: __________"), (850, "Score:")],
    "h1": "A. Multiple choice (2 marks each. Question 6 has several answers)",
    "qs": ["1. Which change absorbs heat?  (A freezing  B melting  C condensing  D deposition)", "2. Sound travels fastest in  (A air  B water  C steel  D a vacuum)",
           "3. Which one shows light travelling straight?  (A shadow  B reflection  C rainbow  D lens)", "4. Which one is a light source?  (A the Moon  B a mirror  C a screen  D the Sun)",
           "5. Normal body temperature is about  (A 27℃  B 37℃  C 47℃  D 57℃)", "6. Which ones speed up evaporation?  (A heating  B sealing  C airflow  D spreading out)"],
    "h2": "B. Fill in the blanks (2 marks each)",
    "7a": "7. An ice lolly seems to give off white \"smoke\". Water vapour in the air", "7b": ["(1) ", "________________", " into tiny droplets and (2) ", "________________", " heat."],
    "8a": ["8. Mia stands 2 m in front of a plane mirror. Her image is (1) ", "________", " m away."], "8b": ["As she walks closer, the size of her image (2) ", "__________________", "."],
    "h3": "C. Drawing (3 marks)", "9": "9. A ray of light hits a plane mirror at O. Draw the normal and the reflected ray.",
    "h4": "D. Long answers (9 marks)", "10": "10. A car travels 36 km in 0.5 h. (1) Find its average speed. (2) What is that in m/s?",
    "11": "11. Why do wet clothes dry faster in a windy place? (4 marks)", "id": "Student ID", "draft": "Rough work (not marked)",
    "dispute": "The scheme does not cover this wording. Please decide", "near": "Close to the scheme, marked generously", "miss": "Does not meet the criteria", "none": "No answer",
    "7.1": ("Says condenses", "Does not say condenses"), "7.2": ("Heat is released", "Heat should be released"),
    "8.1": ("Image and object distances are equal, 4 m in all", "Should be 4 m"), "8.2": ("Correct", "The size does not change"),
    "9.1": ("Angles correct, with arrow", "Angle or arrow is wrong"), "9.2": ("Dashed normal at right angles", "No normal drawn"),
    "10.1": ("Formula, substitution, result and unit all there", "Formula, substitution or unit missing"), "10.2": ("Converted correctly", "Conversion or unit is wrong"),
    "11.1": ("Says air moves faster and evaporation speeds up", "Only one of the two points, or neither"),
}
