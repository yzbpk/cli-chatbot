"""安全计算器：只解析算术表达式，不执行任何名称、调用或属性访问。"""

import ast
import operator

MAX_EXPRESSION_CHARS = 120
MAX_POWER = 12
MAX_VALUE = 10**12

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left = _eval(node.left)
        right = _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_POWER:
            raise ValueError("指数过大")
        result = _BINARY[type(node.op)](left, right)
        if abs(result) > MAX_VALUE:
            raise ValueError("结果过大")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    raise ValueError("只支持数字与 + - * / // % ** 运算")


def calculate(expression: str) -> list[dict[str, str]]:
    """计算算术表达式，返回与搜索工具同形状的结果或错误。"""
    expr = expression.strip()
    if not expr:
        return [{"error": "计算表达式为空"}]
    if len(expr) > MAX_EXPRESSION_CHARS:
        return [{"error": "计算表达式过长"}]

    try:
        tree = ast.parse(expr, mode="eval")
        value = _eval(tree.body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError) as exc:
        return [{"error": f"计算失败：{exc}"}]

    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return [{"title": "计算结果", "summary": f"{expr} = {value}"}]
