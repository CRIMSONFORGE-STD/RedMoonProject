# RedMoonProject

> Título provisório. Um jogo da **CrimsonForge Interactive**.

Boomer shooter em primeira pessoa com o loop de um survivors-like. Você sobrevive a hordas crescentes num deserto de faroeste pós-apocalíptico, onde algo cósmico caiu do céu e está deformando a realidade.

**Pitch:** começa como um duelo de faroeste e termina como um apocalipse ambulante, enquanto a Lua errada nasce sobre o deserto.

## Pilares

1. **Atirar é gostoso:** arma principal com mira manual, recuo e impacto.
2. **Escalada absurda:** você começa frágil e termina destruindo centenas de inimigos.
3. **Movimento é defesa:** velocidade, dash e pulo são a principal forma de sobreviver.
4. **O deserto enlouquece:** o horror cósmico cresce ao longo da run.

## Estado atual

Em prototipagem. O protótipo cinza responde uma pergunta só: é divertido ser cercado por centenas de inimigos em primeira pessoa?

- [x] Câmera em primeira pessoa com mouse
- [x] Andar, gravidade e pulo
- [x] Dash e aceleração do movimento
- [ ] Revólver com mira manual e feedback de impacto
- [ ] 2 tipos de inimigo com spawn em ondas
- [ ] XP, subida de nível e tela de 3 escolhas
- [ ] 2 armas secundárias automáticas
- [ ] Indicadores de ameaça fora de visão
- [ ] Teste de desempenho com 300 inimigos (meta: 60 FPS)

## Como rodar

1. Instale o [Godot 4.8](https://godotengine.org/) (versão padrão, sem .NET).
2. Clone o repositório:

   ```powershell
   git clone https://github.com/CRIMSONFORGE-STD/RedMoonProject.git
   ```

3. No Godot, clique em **Importar** e escolha o arquivo `project.godot`.
4. Rode o projeto com **F5**. A cena principal é `scenes/levels/teste_level.tscn`.

## Controles

| Ação | Tecla |
|---|---|
| Andar | W, A, S, D |
| Olhar | Mouse |
| Pular | Espaço |
| Dash | Shift |
| Soltar o cursor | Esc |

## Estrutura

```
scenes/
├── player/    cena e script do jogador
└── levels/    cenas de teste
```

## Tecnologia

- **Engine:** Godot 4.8 (Forward Plus)
- **Física:** Jolt Physics
- **Linguagem:** GDScript
