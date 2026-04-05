%% risk_rules.pl - 契約書リスク評価ルール
%%
%% すべての事実は Python (PrologBridge) から動的にアサートされる:
%%   clause_exists(ContractId, ClauseType)  -- 契約書から抽出された条項
%%   clause_term(ContractId, ClauseType, Key, Value) -- 抽出キーターム
%%   required_clause(ClauseType)  -- ポリシー: 必須条項
%%   threshold(ClauseType, Key, Operator, Value) -- ポリシー: 閾値
%%   acceptable_value(ClauseType, Key, Value) -- ポリシー: 許容値
%%   weight(ClauseType, Weight)  -- ポリシー: 重み
%%   expected_bool(ClauseType, Key, ExpectedValue) -- ポリシー: bool期待値
%%
%% 評価結果:
%%   risk(ContractId, ClauseType, Level, Reason)

:- dynamic clause_exists/2.
:- dynamic clause_term/4.
:- dynamic required_clause/1.
:- dynamic threshold/4.
:- dynamic acceptable_value/3.
:- dynamic weight/2.
:- dynamic expected_bool/3.

%% ============================================================
%% RED: 必須条項の欠落
%% ============================================================
risk(CID, Type, red, 'required clause is missing') :-
    required_clause(Type),
    \+ clause_exists(CID, Type).

%% ============================================================
%% RED: 最低閾値違反 (actual < min)
%% ============================================================
risk(CID, Type, red, Reason) :-
    threshold(Type, Key, min, MinVal),
    clause_term(CID, Type, Key, Actual),
    number(Actual),
    Actual < MinVal,
    atomic_list_concat(
        [Key, ': ', Actual, ' < minimum ', MinVal], Reason
    ).

%% ============================================================
%% RED: 最大閾値違反 (actual > max)
%% ============================================================
risk(CID, Type, red, Reason) :-
    threshold(Type, Key, max, MaxVal),
    clause_term(CID, Type, Key, Actual),
    number(Actual),
    Actual > MaxVal,
    atomic_list_concat(
        [Key, ': ', Actual, ' > maximum ', MaxVal], Reason
    ).

%% ============================================================
%% RED: 許容値に含まれない
%% ============================================================
risk(CID, Type, red, Reason) :-
    acceptable_value(Type, Key, _),
    clause_term(CID, Type, Key, Actual),
    \+ acceptable_value(Type, Key, Actual),
    atomic_list_concat(
        [Key, ': ', Actual, ' is not in acceptable values'], Reason
    ).

%% ============================================================
%% RED: bool 期待値違反 (actual != expected)
%% ============================================================
risk(CID, Type, red, Reason) :-
    expected_bool(Type, Key, Expected),
    clause_term(CID, Type, Key, Actual),
    Actual \= Expected,
    atomic_list_concat(
        [Key, ': ', Actual, ' but expected ', Expected], Reason
    ).

%% ============================================================
%% YELLOW: 最低閾値に近い (min <= actual < min * 1.2)
%% ============================================================
risk(CID, Type, yellow, Reason) :-
    threshold(Type, Key, min, MinVal),
    clause_term(CID, Type, Key, Actual),
    number(Actual),
    Actual >= MinVal,
    WarningVal is MinVal * 1.2,
    Actual < WarningVal,
    atomic_list_concat(
        [Key, ': ', Actual, ' is close to minimum ', MinVal], Reason
    ).

%% ============================================================
%% YELLOW: 最大閾値に近い (max * 0.8 < actual <= max)
%% ============================================================
risk(CID, Type, yellow, Reason) :-
    threshold(Type, Key, max, MaxVal),
    clause_term(CID, Type, Key, Actual),
    number(Actual),
    Actual =< MaxVal,
    WarningVal is MaxVal * 0.8,
    Actual > WarningVal,
    atomic_list_concat(
        [Key, ': ', Actual, ' is close to maximum ', MaxVal], Reason
    ).

%% ============================================================
%% YELLOW: 自動更新が有効
%% ============================================================
risk(CID, auto_renewal, yellow, 'auto-renewal is enabled') :-
    clause_term(CID, auto_renewal, auto_renewal, true),
    \+ risk(CID, auto_renewal, red, _).

%% ============================================================
%% GREEN: 条項が存在し、RED/YELLOW のルールが発火しない
%% ============================================================
risk(CID, Type, green, 'meets all policy requirements') :-
    clause_exists(CID, Type),
    \+ risk(CID, Type, red, _),
    \+ risk(CID, Type, yellow, _).
