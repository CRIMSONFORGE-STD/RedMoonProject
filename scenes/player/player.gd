extends CharacterBody3D

@export var mouse_sensitivity: float = 0.003
@export var speed: float = 8.0
@export var jump_velocity: float = 5.0
@export var acceleration: float = 60.0
@export var friction: float = 50.0

#Variáveis de tiro
@export var fire_cooldown: float = 0.4
var fire_cooldown_left: float = 0.0
@onready var shoot_ray: RayCast3D = $Head/Camera3D/ShootRay

@export var recoil_distance: float = 0.08
@export var recoil_angle: float = 12.0
@export var recoil_recovery: float = 10.0

@onready var weapon_holder: Node3D = $Head/Camera3D/WeaponHolder
@onready var weapon_rest: Vector3 = weapon_holder.position

# Variáveis Dash
@export var dash_speed: float = 20.0
@export var dash_duration: float = 0.15
@export var dash_cooldown: float = 0.8

var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")

var dash_time_left: float = 0.0
var dash_cooldown_left: float = 0.0
var dash_direction: Vector3 = Vector3.ZERO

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
		
	# Relógio do Dash
	dash_time_left = move_toward(dash_time_left, 0.0, delta)
	dash_cooldown_left = move_toward(dash_cooldown_left, 0.0, delta)
	
	# Relógio do Tiro
	fire_cooldown_left = move_toward(fire_cooldown_left, 0.0, delta)
	
	var input_dir: Vector2 = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var direction: Vector3 = (transform.basis * Vector3(input_dir.x, 0, input_dir.y)).normalized()
	
	if Input.is_action_just_pressed("dash") and dash_cooldown_left <= 0.0:
		dash_time_left = dash_duration
		dash_cooldown_left = dash_cooldown
		dash_direction = direction
		if dash_direction == Vector3.ZERO:
			dash_direction = -transform.basis.z
	
	var horizontal: Vector2 = Vector2(velocity.x, velocity.z)
	var target: Vector2 = Vector2(direction.x, direction.z) * speed

	var rate: float = friction
	if direction != Vector3.ZERO:
		rate = acceleration

	horizontal = horizontal.move_toward(target, rate * delta)
	
	velocity.x = horizontal.x
	velocity.z = horizontal.y
	
	if dash_time_left > 0.0:
		velocity.x = dash_direction.x * dash_speed
		velocity.z = dash_direction.z * dash_speed
	
	if Input.is_action_just_pressed("jump") and is_on_floor():
		velocity.y = jump_velocity
	
	if Input.is_action_just_pressed("shoot") and fire_cooldown_left <= 0.0:
		shoot()
	
	move_and_slide()
	
# Tiro
func shoot() -> void:
	fire_cooldown_left = fire_cooldown
	weapon_holder.position.z = weapon_rest.z + recoil_distance
	weapon_holder.rotation.x = deg_to_rad(recoil_angle)
	shoot_ray.force_raycast_update()

	if shoot_ray.is_colliding():
		var target_hit: Object = shoot_ray.get_collider()
		print("Acertou: ", target_hit.name)
	else:
		print("Errou")
		
func _process(delta: float) -> void:
	var weight: float = recoil_recovery * delta
	weapon_holder.position = weapon_holder.position.lerp(weapon_rest, weight)
	weapon_holder.rotation.x = lerp(weapon_holder.rotation.x, 0.0, weight)
