"""Reference outcome plan template.

Served by GET /api/v1/outcomes/template. The file is a fully filled
example (a one-year Spanish fluency plan) preceded by usage guidance,
because plans are authored primarily by AI assistants that learn the
format best from a complete example. Relative dates ({months: 3}) are
resolved against the plan's start_date at import time.
"""

OUTCOME_TEMPLATE = """\
# taskd outcome plan
#
# This file is the format taskd imports on the Outcomes page
# (Outcomes -> Import plan). Hand it to your AI assistant together
# with your goal, or fill it in by hand.
#
# Sections:
#   habits            recurring commitments. taskd keeps ONE active
#                     occurrence of each and rolls it forward as you
#                     complete it - completing an overdue occurrence
#                     skips the missed ones.
#   milestones        dated progress checkpoints (become one-off tasks).
#   tasks             one-off work items.
#
# Fields:
#   cadence           daily | weekly | monthly | yearly
#   every             interval count (2 = every 2 weeks for a weekly habit)
#   day               weekday name for weekly habits (monday..sunday),
#                     day of month (1-31) for monthly habits
#   start / end       bound a habit in time (end stops the chain);
#                     habits without an end are bounded by the plan's
#                     target_date - the plan finishes with its target
#   due               absolute date (2027-03-31) or offset from the
#                     plan's start_date: {days: 7}, {weeks: 6},
#                     {months: 3}, {years: 1}
#
# Keep the plan actable, not aspirational: every item is something you
# can check off on a given day.

name: Become fluent in Spanish
description: |
  **The goal, stated honestly.** "Fluent" by December means B2
  conversational: hold unscripted 30-60 minute conversations on everyday
  topics, follow native podcasts and YouTube without English subtitles,
  and read a real novel with occasional lookups. B2 from beginner
  usually takes 500+ guided hours; with about 365 hours of runway plus a
  real head start, the expected landing zone is solid B1 speaking and
  B1-B2 listening. Listening always outpaces speaking - do not panic
  when you understand more than you can say.

  **Dialect.** Target neutral Latin American Spanish with a Mexican
  accent. Mexican Spanish has the biggest media and tutor pool and clear
  standard pronunciation. Learn to understand Costa Rican and Panamanian
  too; speak Mexican. All three use ustedes and tú, so the Duolingo
  Latin American default already fits.

  **Introvert tactics.** AI calls first, humans second - 50+ Max calls
  before or alongside tutor lessons, so lesson one feels like practice,
  not performance. Same tutor every time; regulars remove the new-person
  tax. Prep 3 topics before every lesson: something you did this week, a
  show you are watching, a question about their city. The AI never
  judges - rambling is the point. Shadowing is speaking reps with no
  audience.

  **Tracking.** One metric: Dreaming Spanish input hours - about 90 by
  March 31, 200 by June 30, 320 by September 30, 400 by December 31.
  Decide quarterly, never weekly. Around the intermediate transition it
  will feel like "I understand nothing now" - that is the gap between
  learner and native content, and it closes with hours, not new apps.
  Minimum viable day: 25 minutes of any input. Never zero, never
  guilt-trip a light day. Missed a week? Resume the normal schedule; do
  not binge to catch up.

  **Quarterly checkpoints** - re-run the same three tests (recorded
  monologue, native clip %, hardest Dreaming Spanish video followed
  cold) at the end of March, June, September, and December:

  | Check                    | Mar 31        | Jun 30          | Sep 30          | Dec 31            |
  |--------------------------|---------------|-----------------|-----------------|-------------------|
  | DS video followed cold   | Beginner      | Beg/Int border  | Intermediate    | Adv. Intermediate |
  | Native clip understood   | ~20%          | ~40%            | ~60%            | ~75%              |
  | Recorded monologue       | Pauses ok     | 3 min flowing   | 3+ min comfort  | 5 min + opinion   |
  | Reading                  | A1 reader ok  | A2, no dict.    | B1 reader       | First real novel  |

start_date: 2027-01-01
target_date: 2027-12-31
tags: [spanish]

resources:
  - name: Dreaming Spanish Premium
    role: Core comprehensible-input videos; the input-hour tracker lives here
    cost: $7.99/mo
  - name: Language Transfer
    role: Audio grammar course that teaches thinking in Spanish
    cost: free
  - name: Pimsleur Latin American
    role: Audio speaking drills for walks, commutes, chores
    cost: ~$15/mo, cancel when done
  - name: Duolingo Max
    role: Daily habit and vocab review; AI video calls for speaking reps
    cost: existing subscription
  - name: Lingopie
    role: Native shows with smart subtitles
    cost: existing subscription
  - name: iTalki
    role: 1:1 human practice with Mexican community tutors
    cost: $8-15/lesson

success_criteria:
  - Hold an unscripted 30-60 minute conversation on everyday topics
  - Follow native Mexican podcasts and YouTube without English subtitles
  - Read a real novel with occasional lookups
  - The December recording is clearly ahead of the January baseline

habits:
  # The daily hour (weekday template)
  - name: Dreaming Spanish input - 25 min
    description: The anchor. Never skip. Superbeginner to Beginner to
      Intermediate as the year goes on.
    cadence: daily
    priority: high
    start: 2027-01-01
  - name: Audio lesson - Language Transfer or Pimsleur, 15 min
    description: On walks, drives, dishes. Think in Spanish, not about Spanish.
    cadence: daily
    start: 2027-01-01
  - name: Duolingo streak - 10 min
    cadence: daily
    start: 2027-01-01
  - name: Rotating block - graded reader, Lingopie, or AI call, 10-20 min
    cadence: daily
    start: 2027-01-01
  - name: Weekend long session - 90 min
    description: Lingopie movie or Dreaming Spanish binge. One light day
      per weekend is allowed; zero days are not.
    cadence: weekly
    day: saturday
    start: 2027-01-02

  # Q1 - build the engine (Jan-Mar)
  - name: Pimsleur Level 1 - one lesson
    description: One per day; repeat any lesson that felt shaky.
    cadence: daily
    start: 2027-01-01
    end: 2027-02-15
  - name: Language Transfer - 3 lessons this week
    cadence: weekly
    day: sunday
    start: 2027-01-03
    end: 2027-03-31
  - name: Duolingo Max AI call - 1-2 short calls this week
    description: Clumsy is fine. The AI does not care.
    cadence: weekly
    day: sunday
    start: 2027-01-03
    end: 2027-03-31
  - name: Lingopie episode - Spanish subs on, replay missed phrases
    cadence: weekly
    day: tuesday
    start: 2027-01-05
    end: 2027-03-31

  # Q2 - first human contact (Apr-Jun)
  - name: Duolingo Max AI calls - 3 this week, longer each time
    cadence: weekly
    day: sunday
    start: 2027-04-04
    end: 2027-09-26
  - name: Lingopie - 2 episodes this week
    cadence: weekly
    day: tuesday
    start: 2027-04-06
    end: 2027-06-29
  - name: iTalki lesson with your regular tutor
    description: Ask for a written level rating after each lesson.
    cadence: monthly
    day: 15
    start: 2027-04-15
    end: 2027-06-30

  # Q3 - speaking expansion (Jul-Sep)
  - name: Shadowing - 10 min, mimic a Mexican YouTube clip line by line
    description: Pick a short clip, replay it line by line, mimic out
      loud. Pure speaking reps, zero audience.
    cadence: daily
    start: 2027-07-01
    end: 2027-09-30
  - name: Podcast episodes - 2 this week
    description: How to Spanish, Español con Juan, or Chillingo Español.
    cadence: weekly
    day: wednesday
    start: 2027-07-07
    end: 2027-09-29
  - name: Lingopie episode - try subs off
    cadence: weekly
    day: tuesday
    start: 2027-07-06
    end: 2027-12-28
  - name: iTalki lessons - 2 this month with your regular tutor
    description: Ask for written error corrections after each lesson.
    cadence: weekly
    every: 2
    day: friday
    start: 2027-07-02
    end: 2027-09-30

  # Q4 - consolidation and push (Oct-Dec)
  - name: Duolingo Max AI roleplay - restaurant, host, small talk, your job
    cadence: weekly
    day: sunday
    start: 2027-10-03
    end: 2027-12-26
  - name: iTalki lesson - weekly
    description: This is where the budget peaks (Nov-Dec).
    cadence: weekly
    day: friday
    start: 2027-10-01
    end: 2027-12-31

  # All year
  - name: Quarterly checkpoint - 3-min video, native clip test, DS placement
    description: Same three tests, same format, so progress is
      comparable. From Q2 on, also collect the tutor's written level
      rating.
    cadence: monthly
    every: 3
    day: 31
    start: 2027-03-31
    end: 2027-12-31

milestones:
  - name: Follow full DS Beginner videos without English
    due: 2027-03-31
    tags: [q1]
  - name: Answer Pimsleur prompts without pausing
    due: 2027-03-31
    tags: [q1]
  - name: 10 Duolingo Max AI calls logged
    due: 2027-03-31
    tags: [q1]
  - name: ~90 Dreaming Spanish input hours logged
    due: 2027-03-31
    tags: [q1]
  - name: A 30-minute tutor lesson where you speak at least half the time
    due: 2027-06-30
    tags: [q2]
  - name: Read an A2 graded reader without a dictionary
    due: 2027-06-30
    tags: [q2]
  - name: AI calls feel normal
    due: 2027-06-30
    tags: [q2]
  - name: ~200 cumulative input hours logged
    due: 2027-06-30
    tags: [q2]
  - name: Follow Mexican YouTube unsubtitled
    due: 2027-09-30
    tags: [q3]
  - name: A 45-minute tutor conversation entirely in Spanish
    due: 2027-09-30
    tags: [q3]
  - name: ~320 cumulative input hours logged
    due: 2027-09-30
    tags: [q3]
  - name: Argue an opinion for 5 minutes
    due: 2027-12-31
    tags: [q4]
  - name: Describe a movie plot without switching to English
    due: 2027-12-31
    tags: [q4]
  - name: Handle an unexpected topic change
    due: 2027-12-31
    tags: [q4]
  - name: ~400 cumulative input hours logged
    due: 2027-12-31
    tags: [q4]
  - name: Tutor rating at B1 or better
    due: 2027-12-31
    tags: [q4]

tasks:
  # Baseline - do this before January 1 and keep the results
  - name: Record 3-minute baseline video (intro, typical day, something recent)
    description: Spanish only, fillers and silence allowed. Save it -
      this is the "before" photo.
    due: 2026-12-31
    priority: high
    tags: [baseline]
  - name: Native clip test - note your honest % understood of 5 min of Mexican video
    due: 2026-12-31
    tags: [baseline]
  - name: Dreaming Spanish placement - note the hardest video you follow cold
    due: 2026-12-31
    tags: [baseline]
  # Q2 setup
  - name: Book 3 iTalki trial lessons with Mexican community tutors
    description: $5-15 each. Pick one you click with.
    due: 2027-04-07
    priority: high
  - name: Pick your regular tutor and move to monthly bookings
    due: 2027-04-30
  - name: Get 2-3 A1-A2 graded readers (Short Stories in Spanish, Lecturas Graduadas)
    due: 2027-04-15
  - name: Try the DELE A1/A2 sample papers at home
    description: The Instituto Cervantes publishes free sample papers
      with audio.
    due: 2027-06-15
  # Q3-Q4
  - name: Cancel Pimsleur once the levels you want are done
    due: 2027-09-30
  - name: Get El Principito, then queue a YA book or a Mexican author
    due: 2027-10-15
  - name: Take a real run at the DELE A2 paper (or B1 if ahead)
    due: 2027-12-15
  - name: Record the December 5-minute video and compare to the January baseline
    due: 2027-12-15
  - name: Set the 2028 goal (C1? a trip?)
    due: {months: 12}
"""
