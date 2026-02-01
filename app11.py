import streamlit as st
import random
import pandas as pd
import os
import traceback

# --- 定数設定 ---
RANKING_FILE = "ranking.csv"
MAX_DISTANCE = 100
BASE_COST = 5
MOVE_LIMIT = 15

# --- クラス定義：敵基地 ---
class EnemyBase:
    def __init__(self, coordinate, rank_name):
        self.coordinate = coordinate
        self.rank_name = rank_name
        self.is_active = True
        
        # 攻撃範囲(射程)をランダム決定
        self.attack_range = random.randint(3, 8)

        # ランクに応じたパラメータ
        if rank_name == "要塞(強)":
            self.loot_fuel = 60
            self.attack_power = 50
        elif rank_name == "駐屯地(中)":
            self.loot_fuel = 40
            self.attack_power = 30
        else: # 監視塔(小)
            self.loot_fuel = 20
            self.attack_power = 15

    def calculate_damage(self, player_x):
        dist = abs(self.coordinate - player_x)
        if dist == 0:
            return 0

        # 射程内ならダメージ計算
        if dist < self.attack_range:
            # 安全のため計算を分割
            power = self.attack_power
            decay = 2 ** (distance_correction(dist))
            damage_cap = power // decay
        else:
            damage_cap = 0

        if damage_cap >= 1:
            return random.randint(1, damage_cap)
        return 0

    def get_info(self):
        return f"[{self.rank_name} @ X={self.coordinate}]"

def distance_correction(dist):
    # 計算エラー防止用
    return max(0, dist - 1)

# --- ログ機能 ---
def add_log(message):
    if 'logs' not in st.session_state:
        st.session_state.logs = []
    st.session_state.logs.insert(0, message)

# --- 初期化 ---
def init_game(full_reset=False):
    if full_reset:
        st.session_state.fuel = 100
        st.session_state.grand_total_score = 0
        st.session_state.stage_num = 1
        st.session_state.logs = []
        add_log("=== 新規ゲーム開始 ===")

    st.session_state.current_x = 0
    st.session_state.stage_damage_taken = 0
    st.session_state.stage_looted_fuel = 0
    st.session_state.game_state = "playing"
    
    # 敵生成
    setup_enemies()

def setup_enemies():
    enemies = []
    ranks = ["要塞(強)", "駐屯地(中)", "監視塔(小)"]
    stage = st.session_state.stage_num
    
    # 難易度調整
    base = 3
    diff = (stage - 1) // 2
    
    # 前半エリア
    c1 = random.randint(base, base + 2) + diff
    locs1 = random.sample(range(1, 51), min(50, c1))
    
    # 後半エリア
    c2 = random.randint(base, base + 2) + diff
    locs2 = random.sample(range(51, 101), min(50, c2))
    
    for loc in locs1 + locs2:
        rank = random.choice(ranks)
        enemies.append(EnemyBase(loc, rank))
    
    st.session_state.enemies = enemies
    # 獲得可能な最大燃料を計算
    total = sum(e.loot_fuel for e in enemies)
    st.session_state.total_possible_fuel = total
    
    add_log(f"STAGE {stage} 開始 (敵: {len(enemies)}箇所)")

# --- ランキング管理 ---
def load_ranking():
    if not os.path.exists(RANKING_FILE):
        return pd.DataFrame(columns=["Name", "Stage", "Score"])
    
    if os.path.getsize(RANKING_FILE) == 0:
        return pd.DataFrame(columns=["Name", "Stage", "Score"])

    try:
        return pd.read_csv(RANKING_FILE)
    except Exception:
        return pd.DataFrame(columns=["Name", "Stage", "Score"])

def save_score(name, stage, score):
    df = load_ranking()
    new_data = {"Name": name, "Stage": stage, "Score": score}
    new_record = pd.DataFrame([new_data])
    
    df = pd.concat([df, new_record], ignore_index=True)
    df = df.sort_values(by="Score", ascending=False)
    
    df.to_csv(RANKING_FILE, index=False)
    return df

# --- ターン処理 ---
def process_turn(move):
    sx = st.session_state.current_x
    fuel = st.session_state.fuel
    
    add_log(f"--- 移動: {move} ---")
    
    # 移動
    sx += move
    if sx < 0:
        sx = 0
        add_log("これ以上戻れません (X=0)")
    st.session_state.current_x = sx

    # コスト
    cost = BASE_COST + abs(move)
    fuel -= cost
    
    if fuel <= 0:
        trigger_game_over("燃料切れ (移動中)")
        return

    # 敵判定
    active_e = [e for e in st.session_state.enemies if e.is_active]
    dmg_total = 0
    
    for e in active_e:
        dist = abs(sx - e.coordinate)
        if dist == 0:
            loot = e.loot_fuel
            fuel += loot
            st.session_state.stage_looted_fuel += loot
            e.is_active = False
            add_log(f"★ 制圧！ {e.rank_name} (+{loot})")
        else:
            dmg = e.calculate_damage(sx)
            if dmg > 0:
                dmg_total += dmg
                dr = "前方" if e.coordinate > sx else "後方"
                add_log(f"敵襲！ {dr}基地(X={e.coordinate}) -{dmg}")

    st.session_state.stage_damage_taken += dmg_total
    fuel -= dmg_total

    if fuel <= 0:
        st.session_state.fuel = 0
        trigger_game_over("燃料切れ (被弾)")
        return

    st.session_state.fuel = fuel

    # クリア判定
    if sx >= MAX_DISTANCE:
        calc_stage_score()
        st.session_state.game_state = "stage_clear"

def calc_stage_score():
    fuel = st.session_state.fuel
    sx = st.session_state.current_x
    looted = st.session_state.stage_looted_fuel
    possible = st.session_state.total_possible_fuel
    dmg = st.session_state.stage_damage_taken

    s_loot = 0
    if possible > 0:
        s_loot = int((looted / possible) * 10000)
    
    s_fuel = max(0, fuel) * 100
    s_coord = sx * 100
    s_dmg = dmg
    
    total = s_loot + s_fuel + s_coord - s_dmg
    st.session_state.grand_total_score += total
    
    st.session_state.last_stage_score_details = {
        "制圧ボーナス":