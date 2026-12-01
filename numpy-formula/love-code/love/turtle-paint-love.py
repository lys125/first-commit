import turtle
import math

t = turtle
t.penup()
t.goto(0,150)
t.pendown()
t.color('red')
t.begin_fill()
t.fillcolor('red')
t.speed(2)
t.left(45)
t.forward(150)
t.right(45)
t.forward(100)
t.right(45)
t.forward(100)
t.right(45)
t.forward(100)
t.right(45)
t.forward(250 + math.sqrt(2)*100)
t.right(45)
t.forward(100)
t.right(45)
t.forward(100)
t.right(45)
t.forward(100)
t.right(45)
t.forward(150)
t.end_fill()

t.penup()
t.goto(-10,0)
t.pencolor('white')
t.pensize(10)

# L
t.penup()
t.goto(-50, 0)
t.pendown()
t.goto(-50, -80)

# I
t.penup()
t.goto(-100, 0)
t.pendown()
t.goto(-160, 0)

# O
t.penup()
t.goto(10,25)
t.pendown()
t.right(45)
t.circle(25,extent=180)
t.circle(60,55)
t.circle(25,extent=180)
t.goto(10,25)

# V
t.penup()
t.goto(75,80)
t.pendown()
t.goto(100,0)
t.goto(125,80)

# E
t.penup()
t.goto(180,80)
t.pendown()
t.goto(140,80)
t.goto(140,40)
t.goto(180,40)
t.goto(140,40)
t.goto(140,0)
t.goto(180,0)

# U
t.penup()
t.goto(-40,-30)
t.pendown()
t.goto(-40,-80)
t.circle(40,extent=180)
t.goto(40,-30)

t.hideturtle()
turtle.done()
