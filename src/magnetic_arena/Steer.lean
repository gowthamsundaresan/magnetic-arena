import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic
import Mathlib.MeasureTheory.Integral.IntervalIntegral.Basic
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Positivity

noncomputable section
namespace Steer
open Real

structure Ring where
  radius : ℝ
  center : ℝ
  current : Fin 3 → ℝ

abbrev Design := List Ring

def valid (d : Design) : Prop :=
  2 ≤ d.length ∧ d.length ≤ 8 ∧
  (∀ a ∈ d, 60 ≤ a.radius ∧ a.radius ≤ 110 ∧ |a.center| ≤ 100 ∧
    ∀ t, |a.current t| ≤ 1800) ∧
  d.Pairwise (fun a b => 144 ≤ (a.radius - b.radius)^2 + (a.center - b.center)^2)

def power (d : Design) (t : Fin 3) : ℝ :=
  (d.map fun a => (172 / 10000000000 : ℝ) * d.length *
    (2 * π * a.radius / 1000 * a.current t)^2 / (5 / 100000)).sum

def component (d : Design) (t : Fin 3) (r z : ℝ) (axial : Bool) : ℝ :=
  (d.map fun a => a.current t / 10 * ∫ θ in (0 : ℝ)..(2 * π),
    a.radius * (if axial then a.radius - r * cos θ else (z - a.center) * cos θ) /
    (Real.sqrt ((r - a.radius)^2 + (z - a.center)^2 +
      2 * r * a.radius * (1 - cos θ)))^3).sum

def weight (d : Design) (t : Fin 3) (r z : ℝ) : ℝ :=
  let b := Real.sqrt ((component d t r z true)^2 + (component d t r z false)^2)
  max 0 (min 1 ((6 / 5 - b) / (2 / 5)))

def grid (n : ℕ) (f : ℝ → ℝ → ℝ) : ℝ :=
  ∑ j ∈ Finset.range (160 * n), ∑ i ∈ Finset.range (50 * n),
    f (((i : ℝ) + 1 / 2) / n) (((j : ℝ) + 1 / 2) / n - 80)

def area (n : ℕ) (r : ℝ) : ℝ := 2 * r / n

def mask (n : ℕ) (p r z : ℝ) : ℝ :=
  max 0 (min (area n r) (100 - (z - p)^2 - (r - 1 / (2 * n : ℝ))^2))

def checkMask (d : Design) (b : ℝ) (t : Fin 3) (n : ℕ) (offset : ℝ) : Prop :=
  let p := 25 * ((t.val : ℝ) - 1) + offset
  let v := grid n (mask n p)
  let inside := grid n fun r z => weight d t r z * mask n p r z
  let total := grid n fun r z => weight d t r z * area n r
  0 < v ∧ 19 / 20 * v ≤ inside ∧ total - inside ≤ b * v

def Meets (d : Design) (b : ℝ) : Prop :=
  0 ≤ b ∧ b ≤ 100 ∧ valid d ∧ ∀ t : Fin 3, power d t ≤ 120 ∧
    (∀ s ∈ ([-1, 0, 1] : List ℝ), checkMask d b t 2 s) ∧
    (∀ s ∈ ([-1, -1/2, 0, 1/2, 1] : List ℝ), checkMask d b t 4 s)

def Lower (b : ℝ) : Prop := ∀ d u, Meets d u → b ≤ u

end Steer
