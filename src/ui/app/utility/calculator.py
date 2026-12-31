from dialogs import dialogs_information
import ast
import math
import operator
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGridLayout,QLineEdit,QMessageBox,QPushButton,
    QVBoxLayout,QWidget,
)
from i18n import i18n_app
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('utility/calculator')
def calculator_evaluate(text):
    if len(text) > 256:
        raise ValueError("Expression too long")
    binary={
        ast.Add:operator.add,
        ast.Sub:operator.sub,
        ast.Mult:operator.mul,
        ast.Div:operator.truediv,
        ast.Mod:operator.mod,
        ast.Pow:operator.pow,
    }
    def number(node):
        if isinstance(node,ast.Constant):
            if type(node.value) in (int,float):
                value=node.value
            else:
                raise ValueError("Invalid number")
        elif isinstance(node,ast.UnaryOp):
            if isinstance(node.op,(ast.UAdd,ast.USub)):
                value=number(node.operand)
                if isinstance(node.op,ast.USub):
                    value=-value
            else:
                raise ValueError("Invalid operator")
        elif isinstance(node,ast.BinOp) and type(node.op) in binary:
            left,right=number(node.left),number(node.right)
            if isinstance(node.op,ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent too large")
            value=binary[type(node.op)](left,right)
        else:
            raise ValueError("Invalid expression")
        if type(value) not in (int,float) or not math.isfinite(value):
            raise ValueError("Invalid result")
        if abs(value) > 1e100:
            raise ValueError("Result too large")
        return value
    text=text.replace("×", "*").replace("÷", "/").replace("^", "**")
    return number(ast.parse(text,mode="eval").body)
class CalculatorWindow(WindowsFrame):
    icon_name= "computer"
    def __init__(self):
        super().__init__(i18n_text("Calculator"))
        self.resize(330,400)
        page=QWidget()
        layout=QVBoxLayout(page)
        self.display=QLineEdit()
        self.display.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.display.returnPressed.connect(self.calculate)
        layout.addWidget(self.display)
        grid=QGridLayout()
        buttons=[
            ["C", "⌫", "(", ")"],
            ["7", "8", "9", "÷"],
            ["4", "5", "6", "×"],
            ["1", "2", "3", "−"],
            ["0", ".", "=", "+"],
        ]
        for row,labels in enumerate(buttons):
            for column,label in enumerate(labels):
                button=QPushButton(label)
                button.setMinimumHeight(38)
                button.clicked.connect(
                    lambda checked=False,value=label:self.press(value)
                )
                grid.addWidget(button,row,column)
        layout.addLayout(grid)
        self.set_work(page)
        self.add_action("File", "Close",self.close_window)
        self.display.setFocus()
    def press(self,value):
        if value == "C":
            self.display.clear()
        elif value == "⌫":
            self.display.backspace()
        elif value == "=":
            self.calculate()
        else:
            self.display.insert("-" if value == "−" else value)
        self.display.setFocus()
    def calculate(self):
        try:
            value=calculator_evaluate(self.display.text())
            self.display.setText(format(value, ".14g"))
            self.status_bar.clearMessage()
        except (ValueError,SyntaxError,ArithmeticError,OverflowError):
            self.status_bar.showMessage(i18n_text("Invalid expression"))
        self.display.selectAll()
    def show_about(self):
        dialogs_information(
            self,i18n_text("Calculator"),
            i18n_text("Arithmetic calculator"),
        )
def calculator_launch(path=None):
    return windows_manager().open(CalculatorWindow())
