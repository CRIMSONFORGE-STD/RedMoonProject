extends CharacterBody3D

@export var mouse_sensitivity: float = 0.003
@export var speed: float = 8.0
@export var jump_velocity: float = 5.0
@export var acceleration: float = 60.0
@export var friction: float = 50.0

var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")

@onready var head: Node3D = $Head


func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		rotate_y(-event.relative.x * mouse_sensitivity)
		head.rotate_x(-event.relative.y * mouse_sensitivity)
		head.rotation.x = clamp(head.rotation.x, deg_to_rad(-85), deg_to_rad(85))

	if event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		
# Gravidade e Movimentação
func _physics_process(delta: float) -> void: 
	if not is_on_floor():
		velocity.y -= gravity * delta
	
	var input_dir: Vector2 = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var direction: Vector3 = (transform.basis * Vector3(input_dir.x, 0, input_dir.y)).normalized()
	
	var horizontal: Vector2 = Vector2(velocity.x, velocity.z)
	var target: Vector2 = Vector2(direction.x, direction.z) * speed

	var rate: float = friction
	if direction != Vector3.ZERO:
		rate = acceleration

	horizontal = horizontal.move_toward(target, rate * delta)
	
	velocity.x = horizontal.x
	velocity.z = horizontal.y
	
	if Input.is_action_just_pressed("jump") and is_on_floor():
		velocity.y = jump_velocity
	
	move_and_slide()
