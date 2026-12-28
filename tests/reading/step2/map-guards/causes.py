"""Why each guard speaks on the PERFECT answer (the labels), read by hand; measure.py fails if a case has no cause.
gap:* causes are not here: measure.py finds them by closing one gap at a time (gaps.py)."""

# G2: (text, number of the fact) -> cause
SUM = "label adds storeys; as parts (ground, above) see column B"
ONE = "one storey, said without a number («أرضي», «دور», «مافيه دور ثاني»)"
CALC = "label multiplies, divides or subtracts"
TWICE = "two singulars counted as 2 («X وY»): two lines, each 1"
PLURAL = "a plural with no number, labelled min 2"
FAR = "the count stands outside the quote (count of a size)"
WORD = "the word itself means 2 («دوبلكس»)"
PART = "one of a pair counted in one word («غرفتين حارس وعامل»: 1 and 1)"
TYPO = "typing slip"
SAME = "copied from another storey or line («نفس الثاني»)"
OWNER = "BC._LEVELS_SAID does not take «ب» before «دورين»"
BARE = "a bare noun beside a counted one («محلين وشقه», «ثلاث غرف وصالة»: the second is 1)"

G2 = {}
for cause, cases in {
    SUM: "flats-004#2 flats-008#0 flats-014#1 flats-022#3 flats-038#5 flats-041#1 flats-063#5 flats-092#3 flats-094#0 flats-097#0 "
         "flats-100#0 home-041#1 work-042#0 flats-029#4 flats-039#4 flats-064#4 flats-068#5 flats-095#9 flats-102#0 home-062#6 work-100#0",
    ONE: "home-016#0 work-029#1 work-032#0 work-054#4 work-055#2 work-078#3 work-090#0 work-095#1",
    CALC: "flats-013#2 flats-055#2 flats-055#3 flats-055#4 flats-055#5 flats-055#6 flats-066#2 home-015#2 home-018#2 home-050#1 home-080#1 home-109#1 "
          "work-004#2 work-004#3 work-004#4 work-025#2 work-026#0 work-031#6 work-044#3 work-074#0 work-087#0",
    TWICE: "flats-077#2 home-024#3 home-025#3 work-016#2 work-053#5 work-059#0 work-070#4 work-085#1 work-088#6 work-092#2 work-097#6",
    PLURAL: "work-001#3 work-009#5 work-020#4 work-042#5 work-053#3 work-053#4 work-053#6 work-070#9 work-093#4",
    FAR: "work-005#6 work-010#1 work-017#5 work-025#1 work-069#1 work-069#2 work-089#1 work-097#1",
    WORD: "home-013#3 home-029#0 home-050#0 home-073#0 flats-107#1",
    PART: "home-037#1 home-037#2 flats-081#6 flats-081#7 work-062#3 work-097#4",
    TYPO: "home-006#0 work-083#1",
    SAME: "flats-088#0 flats-088#1",
    OWNER: "home-102#1",
    BARE: "flats-014#3 flats-088#6",
}.items():
    G2.update({tuple(c.split("#")): cause for c in cases.split()})

G1 = {"work-002": "label fault: its quote is cut inside «ألا تقل»"}
G6 = "the label's quote joins a heading and its item: two quotes (scope_quote) in the answer"

G4L = {"home-074": "«ودون»: BC._NEGATED takes «دون» only without «و»",
       "home-097": "«الاستغناء عن» has no owner (two lines, the second in the same clause)",
       "flats-070": "«مرفوض» has no owner", "flats-103": "«بدل ما ابني» has no owner"}

G5 = {"flats-002": "true total after a sentence that says «كل دور» or «كل شقة»", "flats-020": "true total right after «مو 16 بكل دور»",
      "flats-032": "true total beside «كل دور»", "flats-036": "true total; the sentence began with «كل دور» (×2)",
      "flats-039": "true total after «كل دور شقتين»", "flats-104": "shared by all, after «كل فيلا» (×2)",
      "flats-108": "shared by all, after «كل شقة»", "work-051": "true total after «كل دور» (×2)"}

NOT_ASKED = "a not_requests number: named to him, by design"
NO_KIND = "a true request the labels leave out (no kind for it): naming it is right"
AGAIN = "the same number said again"
OTHER = "no measure of the building («خمس عيال», «ثلاث نجوم», «خمس وخمس»)"
G3 = {("work-005", "١٨"): NO_KIND, ("work-011", "120"): NO_KIND, ("work-014", "٤"): NO_KIND, ("work-025", "4"): NO_KIND,
      ("work-055", "٦"): NO_KIND, ("work-081", "٢٢"): NO_KIND, ("work-095", "٦"): NO_KIND, ("work-098", "١٢٠"): NO_KIND,
      ("flats-020", "١٦"): AGAIN, ("work-035", "دورين"): AGAIN, ("home-009", "خمس"): OTHER, ("flats-055", "ثلاث"): OTHER,
      ("flats-062", "خمس"): OTHER, ("home-039", "مجلسين"): "ruled out («ما ابي مجلسين»)",
      ("work-002", "١٨٠٠"): "label fault of G1's case"}

WISH = "a wish or a dislike no kind holds: naming it is right"
SAID = "the refusal is there as an asked or a storeys line («بدون أدوار علوية» = 1 storey)"
G4 = {"home-039": WISH, "home-064": WISH, "home-067": WISH, "home-105": WISH, "work-022": WISH, "work-040": WISH,
      "home-056": SAID, "home-077": SAID, "work-014": SAID, "work-029": SAID, "work-054": SAID, "work-055": SAID,
      "flats-014": "«متكرره غير الارضي»: counts storeys; BC._GROUND_AFTER wants the number next to «دور»",
      "flats-084": "«غير متساويتين» describes", "work-013": "said twice («لا لا»)", "work-065": "said twice", "work-066": "said twice"}
