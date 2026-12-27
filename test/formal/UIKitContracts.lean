/-
InstructionX 的三个局部模型。只依赖 Lean 4 标准前导库，在 4.37.1 验证。
可选检查命令为 lean -DwarningAsError=true test/formal/UIKitContracts.lean
pytest 不会自动运行本文件。模型只证明以下前提下的规则，不能替代 Python 实现测试。

与实现交叉核对时，使用以下回放和边界测试。
  test/ui_tests/test_uikit_navigation.py
  test/uikit/test_uikit_start_sequences.py
  test/core/plugin_host/test_startup_budget.py
  test/core/plugin_host/test_process_isolation.py

页面编号表示一次 Qt 对象生命周期。每次选页开启新的一段观察，期间只处理销毁通知。
GUI 线程串行判断有效性。忽略已失效的页面，相当于从选择中移除刚销毁的对象。
注册表只建模显式 owner 查询 start 的分支，假设全局内置定义一直可用。
write 只表示作用于该插件的成功注册、精确注销或 clear_owner，步骤视为原子操作。
排除对未注册命名空间调用 unregister 而回退到全局的路径。文本翻译、组件绘制、
异常、线程调度、浮点误差和对象地址不在模型内。
-/

namespace Navigation

abbrev Selection := Option Nat

def expire (destroyed : Nat) (current : Selection) : Selection :=
  if current = some destroyed then none else current

def run (current : Selection) : List Nat → Selection
  | [] => current
  | old :: rest => run (expire old current) rest

theorem keep_other (active old : Nat) (different : active ≠ old) :
    expire old (some active) = some active := by
  simp [expire, different]

theorem drop_current (active : Nat) : expire active (some active) = none := by
  simp [expire]

theorem empty_stays_empty (events : List Nat) : run none events = none := by
  induction events with
  | nil => rfl
  | cons old rest ih => simp [run, expire, ih]

-- 任意有限次、任意顺序、可重复的销毁通知，只有当前对象被销毁才会清空选择。
theorem exact_retirement (active : Nat) (events : List Nat) :
    run (some active) events = if active ∈ events then none else some active := by
  induction events with
  | nil => simp [run]
  | cons old rest ih =>
    by_cases h : active = old
    · subst old
      simp [run, drop_current, empty_stays_empty]
    · simp [run, keep_other active old h, h, ih]

example : run (some 7) [3, 2, 2, 1] = some 7 := by decide
example : run (some 7) [3, 7, 2, 7] = none := by decide

#print axioms keep_other
#print axioms drop_current
#print axioms empty_stays_empty
#print axioms exact_retirement

end Navigation

namespace StartRegistry

-- Nat 分别表示插件命名空间、已注册规格标识和语言标识。
structure State where
  slots : Nat → Option Nat
  locale : Nat

inductive Source where
  | builtin (locale : Nat)
  | custom (token : Nat)
  deriving DecidableEq

inductive Event where
  | write (owner : Nat) (entry : Option Nat)
  | language (locale : Nat)

def resolve (s : State) (owner : Nat) : Source :=
  match s.slots owner with
  | some token => .custom token
  | none => .builtin s.locale

def step (s : State) : Event → State
  | .write target entry =>
      { s with slots := fun who => if who = target then entry else s.slots who }
  | .language locale => { s with locale := locale }

def run (s : State) : List Event → State
  | [] => s
  | e :: rest => run (step s e) rest

def independent (who : Nat) : Event → Prop
  | .write target _ => who ≠ target
  | .language _ => True

theorem registration_wins (s : State) (who token : Nat) :
    resolve (step s (.write who (some token))) who = .custom token := by
  simp [resolve, step]

theorem fallback (s : State) (who : Nat) :
    resolve (step s (.write who none)) who = .builtin s.locale := by
  simp [resolve, step]

theorem one_step (s : State) (who : Nat) (e : Event) (h : independent who e) :
    (step s e).slots who = s.slots who := by
  cases e with
  | write target entry =>
    change who ≠ target at h
    simp [step, h]
  | language locale => rfl

-- 任意其他插件注册、注销及语言切换交错，都不能覆盖本插件的私有槽。
theorem slot_isolation (s : State) (who : Nat) (events : List Event)
    (safe : ∀ e ∈ events, independent who e) :
    (run s events).slots who = s.slots who := by
  induction events generalizing s with
  | nil => rfl
  | cons e rest ih =>
    have first : independent who e := safe e (by simp)
    have later : ∀ f ∈ rest, independent who f := by
      intro f member
      exact safe f (by simp [member])
    rw [run, ih (step s e) later, one_step s who e first]

theorem scoped_query (s : State) (who : Nat) (events : List Event)
    (safe : ∀ e ∈ events, independent who e) :
    resolve (run s events) who =
      match s.slots who with
      | some token => .custom token
      | none => .builtin (run s events).locale := by
  unfold resolve
  rw [slot_isolation s who events safe]

def initial : State := ⟨fun _ => none, 0⟩
example : resolve (run initial [.write 1 (some 8), .language 2]) 1 = .custom 8 := by decide
example : resolve (run initial [.write 1 (some 8), .language 2]) 2 = .builtin 2 := by decide

#print axioms registration_wins
#print axioms fallback
#print axioms one_step
#print axioms slot_isolation
#print axioms scoped_query

end StartRegistry

namespace HostDeadline

-- 只比较离散的单调时钟读数，假定进程仍存活、读取正常且没有发出停止指令。
inductive Phase where
  | starting
  | restarting
  | ready

def limit (phase : Phase) (startup heartbeat : Nat) : Nat :=
  match phase with
  | .starting | .restarting => startup
  | .ready => heartbeat

def expired (phase : Phase) (startup heartbeat elapsed : Nat) : Prop :=
  elapsed > limit phase startup heartbeat

theorem same_startup_budget (startup heartbeat elapsed : Nat) :
    expired .starting startup heartbeat elapsed ↔ expired .restarting startup heartbeat elapsed := by
  rfl

theorem slow_restart (startup heartbeat elapsed : Nat) (past : elapsed > heartbeat)
    (within : elapsed ≤ startup) :
    ¬ expired .restarting startup heartbeat elapsed ∧ expired .ready startup heartbeat elapsed := by
  exact ⟨Nat.not_lt.mpr within, past⟩

theorem deadline_enforced (startup heartbeat elapsed : Nat) (past : elapsed > startup) :
    expired .restarting startup heartbeat elapsed := by
  exact past

example : ¬ expired .restarting 8 2 4 ∧ expired .ready 8 2 4 := by
  exact slow_restart 8 2 4 (by decide) (by decide)

#print axioms same_startup_budget
#print axioms slow_restart
#print axioms deadline_enforced

end HostDeadline
