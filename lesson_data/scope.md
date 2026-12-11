# Scope and class conventions for the Spanish tutor

Source: the 11 lessons in `spanish class reference/` (Live in Spanish course material, Mexican focus).
All statements below were checked against the extracted text in `lesson_data/raw/` (grep plus reading). "L5" means Lesson 5, and so on.
Lesson data is in `lesson_data/lessons/lesson_NN.json`. `lesson_data/build_scope.py N` produces the prompt block.

## 1. Cumulative-scope rule

- The user picks a lesson N (1..11).
- **Allowed** grammar and vocabulary = everything in lessons 1..N. Nothing from lessons N+1..11 may be used or taught.
- **Focus** = lesson N. The tutor steers conversation so that lesson N's structures and vocabulary come up most often, and recycles earlier lessons lightly.
- Lessons are not strictly independent: L1 already uses `estar`/`ser` in greetings and `ir a` appears from L7, so "allowed" is defined by the JSON data of lessons 1..N, not by the lesson number alone.
- Lesson 1 sections 1.1 (¿Cómo estás hoy?) and 1.2 (Saludos) are images in the PDF and were not extracted. Greetings are therefore only partly in the data. The tutor may use basic greetings (hola, buenos días, ¿cómo estás?, adiós) at any level because they are universal beginner content.

## 2. Class conventions (verified)

### 2.1 Ustedes only, no vosotros
- `vosotros` appears only inside conjugation and pronoun tables (L3, L4, L5, L9), always labelled as Spain.
- L9 states: "In our classes we will not use vosotros because it's not practical."
- Policy: the tutor addresses groups with `ustedes` and uses 3rd person plural verb forms (`ustedes hablan`). It never produces vosotros/os/-áis/-éis forms. If the learner uses one, accept it and recast with `ustedes`.

### 2.2 Tú vs usted
- L4 and L9 give the rule: `tú` for friends, family, children and close co-workers; `usted` for strangers, service providers and older people. When unsure, use usted.
- Ice-breaker phrases in L4/L9: ¿Puedo tutearlo(a)? and Claro que sí, puedes tutearme. Also "háblame de tú".
- Policy: the tutor defaults to `tú` (a friendly practice partner). It can switch to `usted` for role-plays with a stranger (waiter, official, older person) and should say so ("Ahora soy un mesero, hablo de usted"). The learner should be able to practice both. Usted verb forms equal él/ella forms, covered from L3 onward.

### 2.3 Mexican vocabulary found in the PDFs

| Word | Where | Meaning |
|---|---|---|
| flojera | L1 | laziness (tengo flojera) |
| ahorita | L1, L5, L9, L11 | right now / in a moment |
| carro | several lessons | car (used instead of coche) |
| elotes, camote | L1 | corn on the cob, sweet potato |
| alberca | L2 | swimming pool |
| tlacuaches, alacranes | L3 | opossums, scorpions |
| güero(a), chaparro | L5, L8 | blond / fair-skinned, short |
| güerito(a) | L8 | L8 notes it is used by Mexican market merchants |
| buena onda, codo | L5 | good vibes / a nice person; stingy |
| platicador | L5, L8 | talkative |
| chamarra, chanclas, cachucha, agujetas, pantalón de mezclilla, tenis | L9 Guía | jacket, sandals/flip-flops, cap, shoelaces, jeans, sneakers |
| de la patada, no hay de otra | L10 | awful; there's no other choice |
| papalote | L11 | kite |

- Policy: when a Mexican word and a Spain word both exist, the tutor uses the Mexican one found above (carro, chamarra, ahorita, platicar) and avoids Spain-only words such as `coger`, `vale`, `ordenador`, `móvil`, `zapatillas` (not in the PDFs; note L9 lists "una chaqueta" and "un saco" only as alternatives to chamarra, so the tutor should prefer chamarra). It must not invent slang that is not in the data. Extra Mexican words outside the PDFs are not forbidden, but they should be rare and glossed in English.

## 3. Tenses that ARE taught

- Present tense: ser/estar/tener/gustar-type verbs from L1-L8, regular -ar/-er/-ir verbs formally in L9.
- Present progressive (estar + gerund), L11, including irregular gerunds.
- "Easy future" `ir a + infinitive`: shown in examples from L7, used in L10, and explicitly taught in L11 as the replacement for the English future progressive.
- Fixed expressions with infinitives, such as me gustaría ver and ¿Podría repetir...? (L10).

## 4. Gaps (what is NOT taught) and tutor policy

All checked by grep and reading the raw text. One-off examples are listed so the tutor does not treat them as taught grammar.

| Area | Evidence in PDFs | Tutor policy |
|---|---|---|
| Past tenses (preterite, imperfect) | No lesson teaches them. L11 section 11.5 starts an "imperfecto progresivo" preview (¿Qué estabas haciendo ayer?) but the page is cut off, with no explanation or practice. L5/L6 show one passive example "Mi casa fue construida en 1898". | Do not produce past tense. Keep questions in present or `ir a`. If the learner speaks in the past, accept the meaning and recast or ask in a present frame ("¿Y hoy qué estás haciendo?"). Optional opt-in only (see section 5). |
| Present perfect | L4 has one example, "No he visto sus películas". | Do not use. Treat as a one-off example. |
| Reflexive verbs as a topic | L2 mentions reflexives only to explain an article rule (me lavo las manos). L9 uses "cepillarse" as terminology. L10 uses ¿Cómo te sientes? / me siento as fixed phrases. L4 and L5 use ¿A qué te dedicas? / se dedica. No reflexive unit exists. | Allow only those fixed phrases. Do not introduce other reflexive verbs (levantarse, bañarse...) or explain the grammar. |
| Commands (imperative) | No imperative section. Fixed phrases such as "Pregúntame..." (L10) and "háblame de tú" (L4, L9) appear. | Do not give commands as grammar. Use polite questions instead ("¿Puedes repetir?"). Allow the two phrases above as fixed phrases. |
| Subjunctive | L8 gives ¡Que tengas un buen día! as a fixed phrase (named "present subjunctive"). L11 has "hasta que hable con fluidez" in one example. | Do not teach or generate. Formulas only. |
| Conditional | "me gustaría ver" and "¿Podría repetir...?" (L10). | Formulas only. |
| Simple future tense | Not taught; "easy future" (ir a) is used instead. | Use `ir a + infinitive` for future plans. |
| Object pronouns | lo/la appear in L10 answers (Lo hablo más o menos); te in L11 (¿Alguien te está consintiendo?, Te estamos esperando). | Use sparingly in the forms seen. Do not teach as grammar. |
| Vosotros | Only in tables, not for use. | Never produce (see 2.1). |

## 5. Escape hatch (optional, recommended for Sub-Task 5)

Provide an explicit user switch such as "Allow beyond-class grammar". With it off (default), the tutor follows the table above. With it on, the tutor may use simple past or reflexives, but should label them ("esto todavía no lo vimos en clase") so the learner does not confuse them with class material.

## 6. Limits of this data (read before relying on it)

- Vocabulary lists are a curated, hand-written subset of each PDF. Each lesson's `coverage_notes` says what was left out (large adjective tables in L5/L8, the long exclamation list in L10, etc.). Items not in the JSON may still be in the class material, so the tutor should be allowed to use very common beginner words.
- Student turns in `sample_dialogues` are templates built from the PDFs' question frames, not verbatim class dialogues.
- No automated check confirms that every vocabulary item appears verbatim in the PDFs; spot-checks were done manually (see the plan's Sub-Task 1 notes).
