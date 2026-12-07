---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-22
---

# 0019. Organizar o código em domínio, portas e adaptadores

## Contexto e problema

As [engineering guidelines](../design/engineering-guidelines.md#agnosticismo-de-ferramenta) põem a ferramenta atrás de porta e adaptador, e a [ADR 0006](./0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) e a [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) aplicam isso à ingestão e ao warehouse. A [regra 2](../design/engineering-guidelines.md#regra-transformacao-separada-de-es) pede a regra de negócio como lógica pura, com leitura e escrita nas bordas. Falta uma decisão que diga como o código do projeto inteiro se organiza, na linha da arquitetura hexagonal [3], para cumprir as duas coisas, em especial o código das regras de contrato, qualidade e mascaramento. A pergunta é: como o código separa a regra de negócio da ferramenta, de modo que só o adaptador mude quando a ferramenta muda?

A [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md) exige um fato do contexto para admitir um padrão. O fato que o plano registra é que as regras de contrato e de qualidade precisam ser testadas sem AWS nem Snowflake: o critério de pronto da tarefa T5 da etapa 0 pede os testes de unidade dessas regras sobre fixtures, sem AWS ([tarefas da etapa 0](../../plan/topicos/etapa-00-base-e-esqueleto.md#tarefas)). A tese do projeto, "ferramenta descartável, domínio firme", dá a mesma razão em escala maior, e a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) pede um código que um engenheiro de dados e o time atual consigam operar e trocar: a troca do Redshift pelo Snowflake na ADR 0017 só tem custo baixo se a regra de negócio não conhecer o motor.

## Forças da decisão

- A regra de negócio é lógica pura, e leitura e escrita ficam nas bordas ([regra 2](../design/engineering-guidelines.md#regra-transformacao-separada-de-es)).
- A ferramenta de cada etapa é decisão de ADR e pode ser trocada, então a regra de negócio depende de portas e nunca de um adaptador ([agnosticismo de ferramenta](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).
- Os testes de unidade da regra rodam sem nuvem, sobre fixtures ([camadas de teste](../design/engineering-guidelines.md#41-camadas-definidas-por-restrição)).
- O time é pequeno, e a organização precisa ser simples de explicar e de seguir ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)).
- A obrigação de uma porta precisa falhar cedo: um adaptador incompleto deve ser achado ao montar a tarefa, e não no meio de um lote.

## Opções consideradas

- **Opção 1: domínio, portas e adaptadores, com a raiz de composição nas tarefas em contêiner.** O domínio guarda a regra de negócio e declara as portas de que precisa. Cada adaptador implementa uma porta com uma ferramenta, e a tarefa em contêiner escolhe os adaptadores e os entrega ao domínio. O domínio só depende das portas, nunca dos adaptadores. As portas são interfaces abstratas, cuja obrigação o Python verifica ao instanciar o adaptador [1], sem prefixo `I` no nome. Vale para o projeto todo. Custa uma indireção a mais para quem lê o código.
- **Opção 2: pastas por etapa do pipeline.** Cada etapa leva a regra, a porta e o adaptador juntos. Aproxima o que muda junto, mas mistura a regra com a ferramenta dentro da mesma pasta e não impede que a regra importe o adaptador.
- **Opção 3: um arquivo único com todas as portas.** Dá um lugar só para consultar as portas, mas o arquivo cresce com cada etapa e junta assuntos sem relação, o que piora a leitura e o conflito de merge.
- **Opção 4: pastas genéricas (`common`, `shared`, `tools`).** Aceita qualquer coisa e acaba como depósito do que não tem dono, sem dizer de que camada o código é. Não impõe a direção da dependência.
- **Opção 5: portas como `Protocol`.** A tipagem estrutural dispensa herança, mas é usada sobretudo por verificadores estáticos de tipo, e uma classe sem a marca de verificação em tempo de execução nem aceita `isinstance` [2]. Sem herdar da porta, o adaptador incompleto só apareceria no verificador de tipos, e não ao instanciar; com herança explícita a porta volta a ser uma classe abstrata, que é a Opção 1. Fica descartada pela força de falhar cedo.
- **Opção 6: a regra dentro das tarefas em contêiner.** É o caminho mais curto, mas a regra passa a depender da ferramenta da tarefa e só roda dentro do contêiner, o que contraria os testes sem nuvem e a [regra 2](../design/engineering-guidelines.md#regra-transformacao-separada-de-es).

## Decisão

Opção escolhida: "Opção 1", porque é a única que impõe a direção da dependência (o domínio nunca importa um adaptador) e que faz um adaptador incompleto falhar ao instanciar, o que cumpre o fato do contexto: testar contrato, qualidade e mascaramento sem AWS nem Snowflake.

- **Camadas.** O domínio guarda a regra de negócio e as portas. Os adaptadores implementam as portas com as ferramentas escolhidas nas ADRs. As tarefas em contêiner são a raiz de composição: montam os adaptadores e os passam ao domínio.
- **Direção da dependência.** O domínio só depende das portas. Um adaptador depende do domínio, para conhecer a porta que implementa. Nenhum código do domínio importa um adaptador.
- **Portas.** São interfaces abstratas, sem prefixo `I` no nome, e não `Protocol`. A obrigação (os métodos que o adaptador precisa ter) é verificada quando o adaptador é instanciado.
- **Alcance.** A organização vale para o projeto todo, e não só para as regras de contrato, qualidade e mascaramento.

A conexão com os contêineres do desenho está na [seção 3.1 do HLD](../design/system-design-hld.md#camadas-do-codigo).

## Consequências

### Positivas

- O domínio é testável sem nuvem, com fixtures e adaptadores falsos.
- Trocar uma ferramenta é trocar o adaptador, como na troca do Redshift pelo Snowflake.
- Um adaptador incompleto falha ao instanciar, antes de processar qualquer lote.

### Negativas

- Cada ferramenta ganha uma porta e um adaptador, uma indireção a mais para quem lê e para quem escreve.
- O formato das portas vira convenção de código, e quem escreve uma porta nova precisa seguir o mesmo modelo.
- A direção da dependência é imposta por um gate de regra de importação, que bloqueia o merge ([gates](../design/engineering-guidelines.md#gates)). A lista de SDKs proibidos ao domínio e às portas passa a ser mais um ponto a manter a cada ferramenta nova.

## Mais informações

1. Python, [`abc`, classes base abstratas](https://docs.python.org/3/library/abc.html): documentação oficial, lida direto. Uma classe com metaclasse derivada de `ABCMeta` não é instanciada enquanto os métodos abstratos não forem implementados.
2. Python, [`typing.Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol): documentação oficial, lida direto. Descreve o uso com verificadores estáticos e a marca `runtime_checkable` para a verificação em tempo de execução.
3. Alistair Cockburn, [Hexagonal architecture](https://alistair.cockburn.us/hexagonal-architecture/) (2005): artigo original do padrão, escrito pelo autor, já citado nas [guidelines](../design/engineering-guidelines.md#agnosticismo-de-ferramenta). A aplicação a pipelines de dados é posição deste projeto 🧭.
