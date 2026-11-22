"""nucleo/switchboard — what is OPEN, and the one door his words take to an open process (V2-931).

Nothing here routes his words before the model: the conversation manager's model reads what is open and decides.

  · `board.open_processes()` — everything that is OPEN, in one list: the Brain Worker processes that run and every
    row that waits on his answer, whoever asked. The model sees it numbered (`#n`) in its OPEN block;
  · `act.deliver(p, text)` — the door of the model's `task_say(#n)`: his words reach that process as he said them (an
    answer to its question, an addition, a correction); `act.stop` ends its row through the one cancel door;
  · `held` — a process the gate has not started yet is listed as such, and his word can start it.

A process receives its chunks in one piece or in five, in order, and decides itself when it has enough to act.
"""
