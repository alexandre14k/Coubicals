import random
SIZE=9
ALL=(1 << SIZE) - 1
CLUES={"Easy":42, "Medium":34, "Hard":28}
def units(index):
    row,col=divmod(index,SIZE)
    return row,col,(row // 3) * 3 + col // 3
def peers(index):
    row,col,box=units(index)
    return tuple(i for i in range(81) if i != index and
                 any(a == b for a,b in zip((row,col,box),units(i))))
PEERS=tuple(peers(i) for i in range(81))
def solution_count(puzzle,limit=2):
    if len(puzzle) != 81 or limit < 1:
        raise ValueError("Invalid number puzzle board or limit")
    board=list(puzzle)
    rows,cols,boxes=[0]*9,[0]*9,[0]*9
    empty=[]
    for index,value in enumerate(board):
        if not isinstance(value,int) or not 0 <= value <= 9:
            raise ValueError("Invalid number puzzle value")
        if not value:
            empty.append(index)
            continue
        r,c,b=units(index)
        bit=1 << (value - 1)
        if (rows[r] | cols[c] | boxes[b]) & bit:
            return 0
        rows[r] |= bit
        cols[c] |= bit
        boxes[b] |= bit
    def search(remaining,cap):
        if not remaining:
            return 1
        best,choices=None,0
        for index in remaining:
            r,c,b=units(index)
            mask=ALL & ~(rows[r] | cols[c] | boxes[b])
            if not mask:
                return 0
            if best is None or mask.bit_count() < choices.bit_count():
                best,choices=index,mask
                if mask.bit_count() == 1:
                    break
        r,c,b=units(best)
        rest=[index for index in remaining if index != best]
        count=0
        while choices and count < cap:
            bit=choices & -choices
            choices ^= bit
            rows[r] |= bit
            cols[c] |= bit
            boxes[b] |= bit
            count += search(rest,cap - count)
            rows[r] ^= bit
            cols[c] ^= bit
            boxes[b] ^= bit
        return count
    return search(empty,limit)
def generate(difficulty="Medium",rng=None):
    target=CLUES[difficulty]
    rng=rng if rng is not None else random.Random()
    best=None
    for _ in range(4):
        def shuffled(values):
            values=list(values)
            rng.shuffle(values)
            return values
        def order():
            return [3 * group + offset for group in shuffled(range(3))
                    for offset in shuffled(range(3))]
        rows,cols=order(),order()
        digits=shuffled(range(1,10))
        solution=tuple(digits[(r * 3 + r // 3 + c) % 9]
                         for r in rows for c in cols)
        puzzle=list(solution)
        remaining=81
        for index in shuffled(range(81)):
            value=puzzle[index]
            puzzle[index]=0
            if solution_count(puzzle) != 1:
                puzzle[index]=value
            else:
                remaining -= 1
                if remaining == target:
                    return tuple(puzzle),solution
        if best is None or remaining < best[0]:
            best=remaining,tuple(puzzle),solution
    return best[1],best[2]
class NumbersGame:
    def __init__(self,puzzle,solution):
        self.puzzle=tuple(puzzle)
        self.solution=tuple(solution)
        self.restart()
    def restart(self):
        self.values=list(self.puzzle)
        self.notes=[frozenset() for _ in range(81)]
        self.undo_stack=[]
        self.redo_stack=[]
    @property
    def solved(self):
        return tuple(self.values) == self.solution
    @property
    def conflicts(self):
        return {i for i,value in enumerate(self.values) if value and
                any(self.values[peer] == value for peer in PEERS[i])}
    @property
    def mistakes(self):
        return {i for i,value in enumerate(self.values)
                if value and value != self.solution[i]}
    def change(self,index,value,pencil=False):
        if not 0 <= index < 81 or not 0 <= value <= 9:
            return False
        if self.puzzle[index]:
            return False
        before=self.values[index],self.notes[index]
        if pencil and value:
            if self.values[index]:
                return False
            after=(0,self.notes[index] ^ {value})
        else:
            after=(value,frozenset())
        if before == after:
            return False
        self.undo_stack.append((index,before,after))
        self.redo_stack.clear()
        self.values[index],self.notes[index]=after
        return True
    def undo(self):
        if not self.undo_stack:
            return None
        index,before,after=self.undo_stack.pop()
        self.values[index],self.notes[index]=before
        self.redo_stack.append((index,before,after))
        return index
    def redo(self):
        if not self.redo_stack:
            return None
        index,before,after=self.redo_stack.pop()
        self.values[index],self.notes[index]=after
        self.undo_stack.append((index,before,after))
        return index
    def hint(self,index):
        candidates=[i for i in range(81)
                      if not self.puzzle[i] and self.values[i] != self.solution[i]]
        if not candidates:
            return None
        if index not in candidates:
            index=candidates[0]
        self.change(index,self.solution[index])
        return index
