# 17. What the data cannot show about how tables hang together is asked, not guessed

- Status: Accepted
- Date: 2026-12-20

## Context

Discovery (ADR 16) was run once on three schemas it had not been developed
against. None declares a foreign key and all key their tables by number. It
missed every threshold it is held to: the fact table was found in two of
three, the rows that count in none, no breakdown from another table, and in
each schema something was wrong without being flagged.

The two schemas it was developed against had hidden why. One declares its
foreign keys; the other keys its tables by text, where a column whose every
value is a key of another table does point at it. With number keys that
shows nothing: a small number is a key of every long table.

Two rules had been written for that case. Lines are tied to a document when
they add up to its total: that held where the document keeps a total and
nowhere else. A column is supposed to point at a table when it is named
after that table's key: right 97 times in 100 on the schema it was tuned on,
it found nothing on `fk_soc` or `CLIENTREF`. And a number key that nobody
declared was then taken for the document's state.

One figure pointed the other way. For the ten joins those schemas need, the
right table was among those whose key holds every value of the column for
eight, and the lists were one to eight tables long. The data can make the
list short. It cannot pick from it.

## Decision

Where the database does not say what hangs on what, discovery **asks before
it drafts**, with lists the data made, and treats the answers as the
database's own word:

1. **Whose lines a table's rows are**, when nothing shows it: the documents
   whose key holds every value of one of its columns, or "none".
2. **What the number columns of the fact table and of its document point
   at**: one question a table, listing each column beside the tables that
   hold its values. What a column's name says is ticked beforehand and still
   has to be confirmed.
3. **Which columns say whether a row counts**, as one list from the
   document's columns and the lines' own, before which values of each count.
   More than one may: a cancelled flag, a kind of document, a kind of line.

A link shown by the data (declared, or lines that add up) is not asked
about. A confirmed link is written into the profile as said by a person
(`evidence: human`). Nothing further is supposed of a table a person was
asked about; of the tables beyond them, links are still supposed by name
and marked as supposed.

Whatever answers these questions may be a person or, later, a model that is
given the same lists. A model picks from the list; it does not add to it.

A database that declares no foreign key is allowed six questions instead of
three (`questions_max_undeclared`), written down before the new questions
were counted on any schema.

## Consequences

- On a database that declares its keys nothing changes.
- "Minimal intervention" is not met on a database that declares none: it is
  asked up to three more questions, each a list to tick.
- The three schemas of the held-out run have been seen and are development
  schemas now. With a knowing person answering, the asking flow finds the
  fact table and its document in all three within six questions. It does
  not yet find a measure that is not a column (price times quantity), a
  second condition on the rows (a kind of line, a cancelled flag beside a
  document kind), or a sign that depends on the document's kind; and some
  breakdowns the answer sheets expect are other columns of a joined table
  than the one discovery labels it by. Those figures say nothing about
  schemas discovery has not seen: that needs new ones.
