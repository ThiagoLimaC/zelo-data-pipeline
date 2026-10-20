# 0002. Definir camadas de teste por restrição, sem proporção prescrita

## Status

Em vigor

## Contexto e problema

Os modelos de divisão de testes divergem sobre qual camada deve ser a maior: a pirâmide (Cohn, 2009) [21] põe a unitária, e o favo de mel (Spotify, 2018) [21][22], o troféu (Dodds) [21][23] e o diamante [21] põem a de integração. Para sistemas de dados, Konieczny propõe o cone de testes de dados, em que os testes sobre o dado têm papel central [20]. Qual modelo o projeto adota, e que proporção entre as camadas ele prescreve? Os números entre colchetes remetem às referências da [seção 8 das engineering guidelines](../design/engineering-guidelines.md#8-referências).

O projeto tem quatro particularidades que os modelos não resolvem sozinhos. A lógica de transformação pode ser escrita em SQL (linguagem de consulta estruturada), e uma camada unitária que não toca o motor de dados não a executa. O defeito mais provável em pipelines é o dado inesperado, que o teste de código não pega porque a fixture só contém o que o autor imaginou. A reprodutibilidade de mês fechado e a idempotência são requisitos que nenhum dos modelos cobre. E a inteligência artificial (IA) escreve parte dos testes, com o risco de teste tautológico e de dublê inventado.

Nenhuma fonte lida traz uma proporção recomendada para pipelines de dados. O Google cita 70/20/10 como ponto de partida, ressalva que a mistura varia por equipe e mantém a forma de pirâmide [15].

## Forças da decisão

- "Unitário" e "integração" significam coisas diferentes para cada equipe, então as camadas precisam de definição própria.
- Cada regra de negócio deve ser verificada onde a lógica real executa, e não onde o teste é mais barato mas não a exercita.
- O dado inesperado só aparece com dado real, e a reprodutibilidade de mês fechado precisa de um teste próprio, com entrada congelada.
- Uma proporção prescrita vira meta, e a meta cria o incentivo de escrever teste barato para fechar a conta.
- As ferramentas ainda não estão decididas, então o modelo não pode depender de uma delas.

## Opções consideradas

- **Opção 1: pirâmide de código com gate de dados à parte.** Separa a integração contínua (CI) da execução. É o modelo que o projeto já tinha, mas a base unitária "maior" empurra para um teste que não executa SQL.
- **Opção 2: cone adaptado, com os testes de dados como camada dominante num formato único.** Dá centralidade ao dado inesperado, mas reúne num só desenho dois momentos distintos, a CI e a execução. Depende de um único artigo recente, lido por extração automática, e a descrição de teste de integração estreito e amplo ali parece inverter a de Fowler.
- **Opção 3: troféu ou diamante adaptado, com gate de dados à parte.** A integração como camada maior combina com SQL e com testes escritos por IA. Os custos são uma integração mais lenta e o risco de o dialeto do motor local divergir do destino. Dodds não trata de dados.

## Decisão

Opção escolhida: "combinar as opções 1 e 3, sem proporção prescrita", porque mantém a separação entre CI e execução, executa cada regra onde a lógica real roda e não cria meta de proporção. Da opção 1 vem a separação entre CI e execução. Da opção 3 vem executar cada regra onde a lógica roda, com o SQL verificado na integração. A forma de troféu não é herdada.

As regras operacionais estão em [`engineering-guidelines.md`, seção 4.1](../design/engineering-guidelines.md#41-camadas-definidas-por-restrição). Em resumo:

1. As camadas de código são definidas pelo que o teste pode tocar: estática, unitário, integração e ponta a ponta.
2. Cada regra de negócio é testada na camada mais barata que ainda executa a lógica real. Quando a lógica só roda no motor de dados, como SQL, a verificação sobe para a integração.
3. A idempotência é teste de integração: executa-se duas vezes sobre o mesmo estado e compara-se o resultado.
4. Os testes de dados (contrato, qualidade, publicação incremental e fechamento mensal) ficam fora das camadas. Rodam na execução, a cada lote. "Gate" tem um só sentido, o das [engineering guidelines, seção 5.2](../design/engineering-guidelines.md#52-gates): mecanismo que bloqueia ou avisa. O gate de merge roda na CI, e o gate de dados roda na execução.
5. Cada regra de contrato e de qualidade tem fixtures de falha e de sucesso, que rodam na CI como teste de código. A lógica de decisão da publicação incremental e do fechamento mensal (o limite de rejeitados: publicar ou abortar) é lógica pura e tem as mesmas fixtures. O efeito dela sobre o motor de dados é verificado na integração.
6. O reprocesso de mês fechado, com entrada congelada, é teste ponta a ponta.
7. Não há proporção prescrita, nem como meta nem como gate de merge. A pergunta de revisão é se a verificação está na camada mais baixa que a captura.
8. O modelo é revisado ao fim da primeira milestone de implementação, com o registro de qual camada pegou cada defeito.

## Consequências

### Positivas

- Sem meta numérica, some o incentivo de escrever teste barato para fechar a conta.
- Cada regra é testada onde executa, inclusive quando a lógica é SQL.
- O dado inesperado, a idempotência e a reprodutibilidade de mês fechado têm teste próprio.
- O modelo não depende de ferramenta, o que mantém o agnosticismo das guidelines.

### Negativas

- Sem número, "qual camada é a maior" não tem resposta objetiva, e a revisão depende de julgamento.
- A integração é mais lenta que a unitária, e o dialeto do motor local pode divergir do destino. Esse risco é inferência do projeto, sem fonte direta.
- Há mais teste a escrever: as fixtures de falha e de sucesso de cada regra de dados e da lógica de decisão da publicação incremental e do fechamento mensal.
- A cobertura de faixas de valor do dado, proposta por Konieczny, não foi adotada. O dado inesperado continua dependendo dos testes na execução.

## Mais informações

As referências [15] e [20] a [23] estão na [seção 8 das engineering guidelines](../design/engineering-guidelines.md#8-referências). A revisão do modelo ao fim da primeira milestone de implementação está registrada na [seção 7 das engineering guidelines](../design/engineering-guidelines.md#7-pontos-em-aberto-e-adiados).
