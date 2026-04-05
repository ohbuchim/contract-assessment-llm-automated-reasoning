%% reasoning_rules.pl - 高度な自動推論ルール
%%
%% 前提: 自社 = customer（サービス利用者）
%%       相手方 = vendor（サービス提供者）
%% 自社がベンダーと締結する契約書のリスクを自社視点で検出する。
%%
%% Python から動的にアサートされる事実:
%%   obligation(Party, Trigger, Action, DeadlineDays)
%%   exclusion(Party, Scope)
%%   right(Party, Action)
%%   breach_consequence(Obligation, Consequence)
%%   risky_vendor_action(Action)
%%   unfair_customer_obligation(Action)
%%
%% 推論結果:
%%   reasoning_finding(Category, Level, Reason)

:- dynamic obligation/4.
:- dynamic exclusion/2.
:- dynamic right/2.
:- dynamic conditional_right/3.
:- dynamic breach_consequence/2.
:- dynamic risky_vendor_action/1.
:- dynamic unfair_customer_obligation/1.
:- dynamic vague_condition/1.
:- dynamic unfair_condition/1.

%% ============================================================
%% パターン1: 義務連鎖チェック (Obligation Chain)
%% ============================================================

chain(Party, Start, End, Days) :-
    obligation(Party, Start, End, D),
    ( D = null -> Days = 0 ; Days = D ).
chain(Party, Start, End, TotalDays) :-
    obligation(Party, Start, Mid, D1),
    ( D1 = null -> Days1 = 0 ; Days1 = D1 ),
    chain(Party, Mid, End, Days2),
    TotalDays is Days1 + Days2,
    Mid \= End.

%% RED: 義務連鎖の合計が長すぎる (90日超)
reasoning_finding(obligation_chain, red, Reason) :-
    chain(Party, Start, End, TotalDays),
    TotalDays > 90,
    Start \= End,
    atomic_list_concat(
        ['義務連鎖: ', Party, ' の義務 "',
         Start, '" から "', End,
         '" まで合計 ', TotalDays,
         ' 日を要します（上限90日超過）'], Reason).

%% YELLOW: ベンダーの義務に期限が未設定
reasoning_finding(obligation_chain, yellow, Reason) :-
    obligation(vendor, Trigger, Action, null),
    atomic_list_concat(
        ['ベンダーの義務に期限なし: "', Trigger,
         '" 発生時に "', Action,
         '" を実施する義務がありますが、期限が定められていません。',
         '自社は対応完了時期を予測できません。'], Reason).

%% YELLOW: 自社の義務に期限が未設定
reasoning_finding(obligation_chain, yellow, Reason) :-
    obligation(customer, Trigger, Action, null),
    atomic_list_concat(
        ['自社の義務に期限なし: "', Trigger,
         '" 発生時に "', Action,
         '" を実施する義務がありますが、期限が定められていません。',
         '曖昧な義務を負うリスクがあります。'], Reason).

%% ============================================================
%% パターン2: 免責と義務の空文検出 (Hollow Obligations)
%% ============================================================

reasoning_finding(hollow_obligation, red, Reason) :-
    obligation(vendor, _, Action, _),
    breach_consequence(Action, Consequence),
    exclusion(vendor, Consequence),
    atomic_list_concat(
        ['空文義務: ベンダーは "', Action,
         '" の義務を負っていますが、違反した場合の結果 "',
         Consequence,
         '" が免責されています。',
         '自社は損害賠償を請求できません。'], Reason).

%% ============================================================
%% パターン3a: ベンダーの未制限行為
%% ============================================================

reasoning_finding(unrestricted_action, red, Reason) :-
    risky_vendor_action(Action),
    \+ right_explicitly_denied(vendor, Action),
    \+ obligation_prevents(vendor, Action),
    atomic_list_concat(
        ['ベンダーの未制限行為: "', Action,
         '" が契約書で明示的に禁止・制限されていません。',
         'ベンダーはこの行為をデフォルトで行使でき、',
         '自社に損害を与える可能性があります。'], Reason).

%% ============================================================
%% パターン3b: 自社への過剰義務
%% ============================================================

reasoning_finding(unfair_obligation, red, Reason) :-
    unfair_customer_obligation(ObligationType),
    obligation(customer, _, ObligationType, _),
    atomic_list_concat(
        ['自社への過剰義務: "', ObligationType,
         '" が自社に課されています。',
         'この義務は一般的に不利であり、',
         '交渉により削除または修正を求めるべきです。'], Reason).

%% ============================================================
%% パターン3c: 権利の非対称性
%% ============================================================

reasoning_finding(asymmetric_right, yellow, Reason) :-
    right(vendor, Action),
    \+ right(customer, Action),
    Action \= 'provide_service',
    Action \= 'access_infrastructure',
    atomic_list_concat(
        ['権利の非対称性: ベンダーは "', Action,
         '" の権利を持っていますが、自社には同等の権利がありません。',
         '対等な権利の付与を交渉してください。'], Reason).

%% ============================================================
%% パターン4: 条件付き権利の妥当性チェック
%% ============================================================

%% YELLOW: 条件付き権利だが条件が曖昧
reasoning_finding(conditional_check, yellow, Reason) :-
    conditional_right(Party, Action, Condition),
    vague_condition(Condition),
    atomic_list_concat(
        ['条件付き権利（曖昧な条件）: ', Party,
         ' は "', Action, '" の権利を持っていますが、',
         '条件 "', Condition, '" が曖昧で実質的に無制限です。',
         '条件の明確化を交渉してください。'], Reason).

%% RED: 条件付き権利だが条件が不公正
reasoning_finding(conditional_check, red, Reason) :-
    conditional_right(vendor, Action, Condition),
    unfair_condition(Condition),
    atomic_list_concat(
        ['条件付き権利（不公正な条件）: ベンダーは "', Action,
         '" の権利を条件 "', Condition, '" で持っていますが、',
         'この条件は自社に著しく不利です。',
         '条件の修正を交渉してください。'], Reason).

%% ============================================================
%% ヘルパー述語
%% ============================================================

right_explicitly_denied(Party, Action) :-
    obligation(Party, _, restricted(Action), _).
right_explicitly_denied(Party, Action) :-
    obligation(Party, _, prohibited(Action), _).
right_explicitly_denied(Party, Action) :-
    atom_concat('restricted_', Action, RestrictedAction),
    right(Party, RestrictedAction).
right_explicitly_denied(vendor, Action) :-
    right(customer, Action),
    \+ right(vendor, Action).
%% 条件付き権利は「制限あり」とみなす（無条件の未制限行為ではない）
right_explicitly_denied(Party, Action) :-
    conditional_right(Party, Action, _).

obligation_prevents(Party, Action) :-
    obligation(Party, _, NoAction, _),
    atom_concat('not_', Action, NoAction).
