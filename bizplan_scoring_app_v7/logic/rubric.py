def level_and_taxonomy(total_score: float, attendance: float = 1.0):
    if attendance < 0.5:
        return "F", "落第"
    if total_score >= 90:
        return "S", "創造"
    if total_score >= 85:
        return "A", "活用"
    if total_score >= 75:
        return "B", "応用"
    if total_score >= 50:
        return "C", "基礎"
    return "D", "追試"
