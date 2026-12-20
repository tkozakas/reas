open Classical

theorem t_intro (P : Prop) : P → P := by
  intro h
  exact h

theorem t_intros (P Q : Prop) : P → Q → P := by
  intros a b
  assumption

theorem t_rintro (P Q : Prop) : P ∧ Q → Q := by
  rintro ⟨a, b⟩
  exact b

theorem t_apply (P Q : Prop) (h : P → Q) (p : P) : Q := by
  apply h
  exact p

theorem t_refine (P Q : Prop) (p : P) (q : Q) : P ∧ Q := by
  refine ⟨p, ?_⟩
  exact q

theorem t_have_show (P Q : Prop) (p : P) (h : P → Q) : Q := by
  have q : Q := h p
  show Q
  exact q

theorem t_constructor (P Q : Prop) (p : P) (q : Q) : P ∧ Q := by
  constructor
  · exact p
  · exact q

theorem t_cases (P Q : Prop) : P ∨ Q → Q ∨ P := by
  intro h
  cases h with
  | inl a => exact Or.inr a
  | inr b => exact Or.inl b

theorem t_rcases (P Q : Prop) : P ∧ Q → P := by
  intro h
  rcases h with ⟨a, _⟩
  exact a

theorem t_obtain (P Q : Prop) : P ∧ Q → P := by
  intro h
  obtain ⟨a, _⟩ := h
  exact a

theorem t_left (P Q : Prop) (p : P) : P ∨ Q := by
  left
  exact p

theorem t_right (P Q : Prop) (q : Q) : P ∨ Q := by
  right
  exact q

theorem t_exists (P : Nat → Prop) (h : P 0) : ∃ n, P n := by
  exists 0

theorem t_exfalso (P : Prop) (h : False) : P := by
  exfalso
  exact h

theorem t_contradiction (P Q : Prop) (p : P) (np : ¬ P) : Q := by
  contradiction

theorem t_specialize (P : Nat → Prop) (h : ∀ n, P n) : P 3 := by
  specialize h 3
  exact h

theorem t_by_cases (P : Prop) : P ∨ ¬ P := by
  by_cases h : P
  · exact Or.inl h
  · exact Or.inr h

theorem t_calc (a b c : Nat) (h1 : a = b) (h2 : b = c) : a = c := by
  calc a = b := h1
    _ = c := h2

theorem t_rfl (a : Nat) : a = a := by
  rfl

theorem t_and_intros (P Q : Prop) (p : P) (q : Q) : P ∧ Q := by
  and_intros
  · exact p
  · exact q
