open Classical

theorem geo004_axioms_inconsistent (U : Type) [Nonempty U]
    (closed open_p : U → Prop)
    (end_point finish_point incident_c incident_o inner_point part_of start_point : U → U → Prop)
    (meet ordered_by : U → U → U → Prop)
    (between_c between_o : U → U → U → U → Prop)
    (f_underlying_curve : U → U)
    (f_sum : U → U → U)
    (h1 : (∀ x1 : U, (∀ x2 : U, ((part_of x2 x1) ↔ ((∀ x3 : U, ((incident_c x3 x2) → (incident_c x3 x1))))))))
    (h2 : (∀ x1 : U, (∀ x2 : U, (∀ x3 : U, ((x1 = (f_sum x2 x3)) ↔ ((∀ x4 : U, ((incident_c x4 x1) ↔ (((incident_c x4 x2) ∨ (incident_c x4 x3)))))))))))
    (h3 : (∀ x1 : U, (∀ x2 : U, ((end_point x1 x2) ↔ (((incident_c x1 x2) ∧ ((∀ x3 : U, (∀ x4 : U, ((((((((part_of x3 x2) ∧ (part_of x4 x2))) ∧ (incident_c x1 x3))) ∧ (incident_c x1 x4))) → (((part_of x3 x4) ∨ (part_of x4 x3)))))))))))))
    (h4 : (∀ x1 : U, (∀ x2 : U, ((inner_point x1 x2) ↔ (((incident_c x1 x2) ∧ (¬ (end_point x1 x2))))))))
    (h5 : (∀ x1 : U, (∀ x2 : U, (∀ x3 : U, ((meet x1 x2 x3) ↔ (((((incident_c x1 x2) ∧ (incident_c x1 x3))) ∧ ((∀ x4 : U, ((((incident_c x4 x2) ∧ (incident_c x4 x3))) → (((end_point x4 x2) ∧ (end_point x4 x3)))))))))))))
    (h6 : (∀ x1 : U, ((closed x1) ↔ (¬ ((∃ x2 : U, end_point x2 x1))))))
    (h7 : (∀ x1 : U, ((open_p x1) ↔ ((∃ x2 : U, end_point x2 x1)))))
    (h8 : (∀ x1 : U, (∀ x2 : U, ((((part_of x2 x1) ∧ (¬ (x2 = x1)))) → (open_p x2)))))
    (h9 : (∀ x1 : U, (∀ x2 : U, (∀ x3 : U, (∀ x4 : U, ((((((((part_of x2 x1) ∧ (part_of x3 x1))) ∧ (part_of x4 x1))) ∧ ((∃ x5 : U, ((((end_point x5 x2) ∧ (end_point x5 x3))) ∧ (end_point x5 x4)))))) → (((((((((((part_of x3 x4) ∨ (part_of x4 x3))) ∨ (part_of x2 x3))) ∨ (part_of x3 x2))) ∨ (part_of x2 x4))) ∨ (part_of x4 x2)))))))))
    (h10 : (∀ x1 : U, (∃ x2 : U, inner_point x2 x1)))
    (h11 : (∀ x1 : U, (∀ x2 : U, ((inner_point x2 x1) → ((∃ x3 : U, (∃ x4 : U, ((meet x2 x3 x4) ∧ (x1 = (f_sum x3 x4))))))))))
    (h12 : (∀ x1 : U, (∀ x2 : U, (∀ x3 : U, (∀ x4 : U, ((((((end_point x2 x1) ∧ (end_point x3 x1))) ∧ (end_point x4 x1))) → (((((x2 = x3) ∨ (x2 = x4))) ∨ (x3 = x4)))))))))
    (h13 : (∀ x1 : U, (∀ x2 : U, ((end_point x2 x1) → ((∃ x3 : U, ((end_point x3 x1) ∧ (¬ (x2 = x3))))))))) :
    False := by
  obtain ⟨x1⟩ := (inferInstance : Nonempty U)
  have h_ep_part : ∀ a b p : U, part_of b a → end_point p a → incident_c p b → end_point p b := by
    intros a b p hba hpa hpb
    apply (h3 p b).mpr
    constructor
    · exact hpb
    · intros u v huv
      obtain ⟨huv1, hpv⟩ := huv
      obtain ⟨huv2, hpu⟩ := huv1
      obtain ⟨hub, hvb⟩ := huv2
      have hua : part_of u a := by
        apply (h1 a u).mpr
        intros z hzu
        exact (h1 a b).mp hba z ((h1 b u).mp hub z hzu)
      have hva : part_of v a := by
        apply (h1 a v).mpr
        intros z hzv
        exact (h1 a b).mp hba z ((h1 b v).mp hvb z hzv)
      apply ((h3 p a).mp hpa).right
      constructor
      · constructor
        · constructor
          · exact hua
          · exact hva
        · exact hpu
      · exact hpv
  have h_split_sep : ∀ c e1 e2 : U, end_point e1 c → end_point e2 c → ¬ e1 = e2 →
      ∃ m : U, ∃ d1 : U, ∃ d2 : U, part_of d1 c ∧ part_of d2 c ∧ meet m d1 d2 ∧ incident_c e1 d1 ∧ ¬ incident_c e1 d2 := by
    intros c e1 e2 he1 he2 hne
    obtain ⟨m, hm⟩ := h10 c
    obtain ⟨hmc, hnm⟩ := (h4 m c).mp hm
    have hme1 : ¬ e1 = m := by
      intro h
      rw [h] at he1
      exact hnm he1
    have hme2 : ¬ e2 = m := by
      intro h
      rw [h] at he2
      exact hnm he2
    obtain ⟨k1, hk1_ex⟩ := h11 c m hm
    obtain ⟨k2, hmeet, hsum⟩ := hk1_ex
    have hsum_iff : ∀ z : U, incident_c z c ↔ (incident_c z k1 ∨ incident_c z k2) := (h2 c k1 k2).mp hsum
    have hk1c : part_of k1 c := by
      apply (h1 c k1).mpr
      intros z hz
      exact (hsum_iff z).mpr (Or.inl hz)
    have hk2c : part_of k2 c := by
      apply (h1 c k2).mpr
      intros z hz
      exact (hsum_iff z).mpr (Or.inr hz)
    obtain ⟨hm_inc, hm_both⟩ := (h5 m k1 k2).mp hmeet
    obtain ⟨hmk1, hmk2⟩ := hm_inc
    have hmk1_ep : end_point m k1 := (hm_both m (And.intro hmk1 hmk2)).left
    have hmk2_ep : end_point m k2 := (hm_both m (And.intro hmk1 hmk2)).right
    have h_not_both : ∀ k : U, part_of k c → end_point m k → incident_c e1 k → incident_c e2 k → False := by
      intros k hkc hmk hi1 hi2
      have he1k : end_point e1 k := h_ep_part c k e1 hkc he1 hi1
      have he2k : end_point e2 k := h_ep_part c k e2 hkc he2 hi2
      have h3ep : ((e1 = e2 ∨ e1 = m) ∨ e2 = m) := h12 k e1 e2 m (And.intro (And.intro he1k he2k) hmk)
      rcases h3ep with h12m | h2meq
      · rcases h12m with h12eq | h1meq
        · exact hne h12eq
        · exact hme1 h1meq
      · exact hme2 h2meq
    have he1c : incident_c e1 c := ((h3 e1 c).mp he1).left
    have he2c : incident_c e2 c := ((h3 e2 c).mp he2).left
    rcases (hsum_iff e1).mp he1c with he1k1 | he1k2
    · rcases (hsum_iff e2).mp he2c with he2k1 | he2k2
      · exfalso
        exact h_not_both k1 hk1c hmk1_ep he1k1 he2k1
      · have hne1k2 : ¬ incident_c e1 k2 := by
          intro h
          exact h_not_both k2 hk2c hmk2_ep h he2k2
        exact Exists.intro m (Exists.intro k1 (Exists.intro k2 (And.intro hk1c (And.intro hk2c (And.intro hmeet (And.intro he1k1 hne1k2))))))
    · rcases (hsum_iff e2).mp he2c with he2k1 | he2k2
      · have hne1k1 : ¬ incident_c e1 k1 := by
          intro h
          exact h_not_both k1 hk1c hmk1_ep h he2k1
        have hmeet_sym : meet m k2 k1 := by
          apply (h5 m k2 k1).mpr
          constructor
          · constructor
            · exact hmk2
            · exact hmk1
          · intros z hz
            obtain ⟨hzk2, hzk1⟩ := hz
            have hz_ep := hm_both z (And.intro hzk1 hzk2)
            constructor
            · exact hz_ep.right
            · exact hz_ep.left
        exact Exists.intro m (Exists.intro k2 (Exists.intro k1 (And.intro hk2c (And.intro hk1c (And.intro hmeet_sym (And.intro he1k2 hne1k1))))))
      · exfalso
        exact h_not_both k2 hk2c hmk2_ep he1k2 he2k2
  obtain ⟨p0, hp0_in⟩ := h10 x1
  obtain ⟨a, hb0_ex⟩ := h11 x1 p0 hp0_in
  obtain ⟨b0, hmeet0, _⟩ := hb0_ex
  obtain ⟨hp0_inc, hp0_both⟩ := (h5 p0 a b0).mp hmeet0
  obtain ⟨hp0a, hp0b0⟩ := hp0_inc
  have hp0_ep : end_point p0 a := (hp0_both p0 (And.intro hp0a hp0b0)).left
  obtain ⟨r, hr_and⟩ := h13 a p0 hp0_ep
  obtain ⟨hr_ep, hp0r⟩ := hr_and
  obtain ⟨q, h_sp1⟩ := h_split_sep a p0 r hp0_ep hr_ep hp0r
  obtain ⟨b1, h_sp2⟩ := h_sp1
  obtain ⟨b2, hb1a, hb2a, hmeet_q, hp0b1, hnp0b2⟩ := h_sp2
  obtain ⟨hq_inc, hq_both⟩ := (h5 q b1 b2).mp hmeet_q
  obtain ⟨hqb1, hqb2⟩ := hq_inc
  have hq_ep_b1 : end_point q b1 := (hq_both q (And.intro hqb1 hqb2)).left
  have hp0_ep_b1 : end_point p0 b1 := h_ep_part a b1 p0 hb1a hp0_ep hp0b1
  have hqp0 : ¬ q = p0 := by
    intro h
    rw [h] at hqb2
    exact hnp0b2 hqb2
  have hb12_eq_q : ∀ z : U, incident_c z b1 → incident_c z b2 → z = q := by
    intros z hzb1 hzb2
    have hz_ep : end_point z b1 := (hq_both z (And.intro hzb1 hzb2)).left
    have h3ep : ((p0 = q ∨ p0 = z) ∨ q = z) := h12 b1 p0 q z (And.intro (And.intro hp0_ep_b1 hq_ep_b1) hz_ep)
    rcases h3ep with hp0qz | hqz
    · rcases hp0qz with hp0q | hp0z
      · exfalso
        exact hqp0 (Eq.symm hp0q)
      · exfalso
        rw [← hp0z] at hzb2
        exact hnp0b2 hzb2
    · exact Eq.symm hqz
  obtain ⟨q1, h_sp3⟩ := h_split_sep b1 q p0 hq_ep_b1 hp0_ep_b1 hqp0
  obtain ⟨u2, h_sp4⟩ := h_sp3
  obtain ⟨u1, hu2b1, hu1b1, hmeet_q1, hqu2, hnqu1⟩ := h_sp4
  have h_disj : ∀ z : U, incident_c z u1 → incident_c z b2 → False := by
    intros z hzu1 hzb2
    have hzb1 : incident_c z b1 := (h1 b1 u1).mp hu1b1 z hzu1
    have hzq : z = q := hb12_eq_q z hzb1 hzb2
    rw [hzq] at hzu1
    exact hnqu1 hzu1
  obtain ⟨q2, hq2_in⟩ := h10 u2
  obtain ⟨hq2u2, hnq2_ep⟩ := (h4 q2 u2).mp hq2_in
  have hq2b1 : incident_c q2 b1 := (h1 b1 u2).mp hu2b1 q2 hq2u2
  have hq2a : incident_c q2 a := (h1 a b1).mp hb1a q2 hq2b1
  have hnq2u1 : ¬ incident_c q2 u1 := by
    intro hq2u1
    exact hnq2_ep (((h5 q1 u2 u1).mp hmeet_q1).right q2 (And.intro hq2u2 hq2u1)).left
  have hnq2b2 : ¬ incident_c q2 b2 := by
    intro hq2b2
    have hq2q : q2 = q := hb12_eq_q q2 hq2b1 hq2b2
    rw [hq2q] at hnq2_ep hq2u2
    exact hnq2_ep (h_ep_part b1 u2 q hu2b1 hq_ep_b1 hq2u2)
  have hs_ex : ∃ s : U, s = f_sum u1 b2 := Exists.intro (f_sum u1 b2) rfl
  obtain ⟨s, hs_eq⟩ := hs_ex
  have hs_iff : ∀ z : U, incident_c z s ↔ (incident_c z u1 ∨ incident_c z b2) := (h2 s u1 b2).mp hs_eq
  have hsa : part_of s a := by
    apply (h1 a s).mpr
    intros z hzs
    rcases (hs_iff z).mp hzs with hzu1 | hzb2
    · exact (h1 a b1).mp hb1a z ((h1 b1 u1).mp hu1b1 z hzu1)
    · exact (h1 a b2).mp hb2a z hzb2
  have hs_ne_a : ¬ s = a := by
    intro h_eq
    rw [← h_eq] at hq2a
    rcases (hs_iff q2).mp hq2a with h1_q2 | h2_q2
    · exact hnq2u1 h1_q2
    · exact hnq2b2 h2_q2
  have hs_op : open_p s := h8 a s (And.intro hsa hs_ne_a)
  obtain ⟨x, hx_ep⟩ := (h7 s).mp hs_op
  have h_no_end : ∀ v1 v2 : U, (∀ z : U, incident_c z s ↔ (incident_c z v1 ∨ incident_c z v2)) →
      (∀ z : U, incident_c z v1 → incident_c z v2 → False) → incident_c x v1 → False := by
    intros v1 v2 hv_iff hv_disj hxv1
    obtain ⟨m, hm_in⟩ := h10 v1
    obtain ⟨d1, hd2_ex⟩ := h11 v1 m hm_in
    obtain ⟨d2, hmeet_m, hv1_sum⟩ := hd2_ex
    have hv1_iff : ∀ z : U, incident_c z v1 ↔ (incident_c z d1 ∨ incident_c z d2) := (h2 v1 d1 d2).mp hv1_sum
    have hd1v1 : part_of d1 v1 := by
      apply (h1 v1 d1).mpr
      intros z hz
      exact (hv1_iff z).mpr (Or.inl hz)
    have hd2v1 : part_of d2 v1 := by
      apply (h1 v1 d2).mpr
      intros z hz
      exact (hv1_iff z).mpr (Or.inr hz)
    obtain ⟨_, hm_ep_both⟩ := (h5 m d1 d2).mp hmeet_m
    have h_half : ∀ w1 w2 : U, part_of w1 v1 → part_of w2 v1 →
        (∀ z : U, incident_c z w1 → incident_c z w2 → end_point z w2) → incident_c x w1 → False := by
      intros w1 w2 hw1v1 hw2v1 hw_ep hxw1
      have ht_ex : ∃ t : U, t = f_sum w1 v2 := Exists.intro (f_sum w1 v2) rfl
      obtain ⟨t, ht_eq⟩ := ht_ex
      have ht_iff : ∀ z : U, incident_c z t ↔ (incident_c z w1 ∨ incident_c z v2) := (h2 t w1 v2).mp ht_eq
      have hts : part_of t s := by
        apply (h1 s t).mpr
        intros z hzt
        apply (hv_iff z).mpr
        rcases (ht_iff z).mp hzt with hzw1 | hzv2
        · left
          exact (h1 v1 w1).mp hw1v1 z hzw1
        · right
          exact hzv2
      have hv1s : part_of v1 s := by
        apply (h1 s v1).mpr
        intros z hz
        exact (hv_iff z).mpr (Or.inl hz)
      have hxt : incident_c x t := (ht_iff x).mpr (Or.inl hxw1)
      have h_comp : part_of t v1 ∨ part_of v1 t :=
        ((h3 x s).mp hx_ep).right t v1 (And.intro (And.intro (And.intro hts hv1s) hxt) hxv1)
      rcases h_comp with htv1 | hv1t
      · obtain ⟨y, hy_in⟩ := h10 v2
        have hyv2 : incident_c y v2 := ((h4 y v2).mp hy_in).left
        have hyt : incident_c y t := (ht_iff y).mpr (Or.inr hyv2)
        exact hv_disj y ((h1 v1 t).mp htv1 y hyt) hyv2
      · obtain ⟨z, hz_in⟩ := h10 w2
        obtain ⟨hzw2, hnz_ep⟩ := (h4 z w2).mp hz_in
        have hzv1 : incident_c z v1 := (h1 v1 w2).mp hw2v1 z hzw2
        have hzt : incident_c z t := (h1 t v1).mp hv1t z hzv1
        rcases (ht_iff z).mp hzt with hzw1 | hzv2
        · exact hnz_ep (hw_ep z hzw1 hzw2)
        · exact hv_disj z hzv1 hzv2
    rcases (hv1_iff x).mp hxv1 with hxd1 | hxd2
    · exact h_half d1 d2 hd1v1 hd2v1 (fun z h1z h2z => (hm_ep_both z (And.intro h1z h2z)).right) hxd1
    · exact h_half d2 d1 hd2v1 hd1v1 (fun z h2z h1z => (hm_ep_both z (And.intro h1z h2z)).left) hxd2
  have hxs : incident_c x s := ((h3 x s).mp hx_ep).left
  rcases (hs_iff x).mp hxs with hxu1 | hxb2
  · exact h_no_end u1 b2 hs_iff h_disj hxu1
  · have hs_iff_sym : ∀ z : U, incident_c z s ↔ (incident_c z b2 ∨ incident_c z u1) := by
      intro z
      constructor
      · intro hzs
        rcases (hs_iff z).mp hzs with h1z | h2z
        · exact Or.inr h1z
        · exact Or.inl h2z
      · intro hz_or
        apply (hs_iff z).mpr
        rcases hz_or with h2z | h1z
        · exact Or.inr h2z
        · exact Or.inl h1z
    exact h_no_end b2 u1 hs_iff_sym (fun z h2z h1z => h_disj z h1z h2z) hxb2

#print axioms geo004_axioms_inconsistent
