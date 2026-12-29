{# Histórico SCD Type 2 derivado dos snapshots diários, e o que os fatos leem dele. Nada aqui conhece uma source:
   relações, colunas e data vêm por parâmetro. #}

{# Inteiro de 60 bits do SHA2 da chave natural; qualquer parte nula dá 0, o "não informado". Data entra já
   formatada pelo chamador, porque o `::varchar` depende do formato da sessão. #}
{% macro chave_inteira(colunas) -%}
coalesce(to_number(left(sha2({{ colunas | join(" || '|' || ") }}, 256), 15), 'XXXXXXXXXXXXXXX'), 0)
{%- endmacro %}

{# Chave do mês de uma data, a de `dim_safra` e `dim_mes_referencia`. #}
{% macro chave_do_mes(data) -%}
{{ chave_inteira(["to_char(date_trunc('month', " ~ data ~ "), 'YYYY-MM-DD')"]) }}
{%- endmacro %}

{# Corte efetivo: o maior entre a data informada e o último dia do saldo diário. É subconsulta, e não consulta em
   tempo de compilação, que o teste unitário não aceita. Reexecutar um dia antigo não faz o resultado andar para trás. #}
{% macro corte_efetivo(saldo, data) -%}
(select greatest('{{ data }}'::date, coalesce(max(data_referencia), '{{ data }}'::date)) from {{ saldo }})
{%- endmacro %}

{# Ordem que escolhe a versão de um evento: a última iniciada até a data dele e, se não há, a primeira conhecida. #}
{% macro ordem_da_versao(inicio, evento) -%}
{{ inicio }} > {{ evento }}, abs(datediff(day, {{ inicio }}, {{ evento }}))
{%- endmacro %}

{# CTEs do histórico, que terminam em `hist_versoes`.
   - `observacoes`: chave, fixas, versionadas e `data_particao`, um estado por registro e dia.
   - `quarentena`: chave e `data_particao`; o dia em quarentena não diz nada sobre a chave.
   - `dias`: coluna `dia`, os dias já processados.
   - `data`: a data informada, a mesma que o modelo usa para filtrar `observacoes`.
   - `anterior`: a própria tabela na carga incremental; `none` na primeira execução e no `--full-refresh`.
   Na incremental, as versões anteriores a `data` que ainda valiam na véspera são reabertas, e os dias de `data`
   em diante decidem de novo quando elas fecham. A chave que só existia no lote errado não volta.
   A data entra literal no filtro, o que poda as partições. Por isso o dia que falhou é reexecutado, mesmo com dias
   posteriores já processados: sem isso o histórico fica sem ele, e nenhum teste acusa. #}
{% macro historico_scd2(observacoes, quarentena, dias, chave, fixas, versionadas, data, anterior=none) -%}
{%- set atributos = fixas + versionadas -%}
{%- set colunas = (chave + atributos) | join(', ') -%}
{%- set por_chave = 'partition by ' ~ (chave | join(', ')) ~ ' order by dia' -%}
hist_anteriores as (
{%- if anterior is not none %}
    select {{ colunas }}, processamento_origem, valid_from, valid_to
    from {{ anterior }}
    where processamento_origem < '{{ data }}'::date
{%- else %}
    select {{ colunas }}, data_particao as processamento_origem, data_particao as valid_from,
        data_particao as valid_to
    from {{ observacoes }}
    where false
{%- endif %}
),

hist_dias as (
    select dia from {{ dias }}
    {%- if anterior is not none %}
    where dia >= '{{ data }}'::date
    {%- endif %}
),

hist_vistas as (
    select distinct {{ colunas }}, data_particao as dia
    from {{ observacoes }}
),

hist_chaves as (
    select {{ chave | join(', ') }} from hist_vistas
    union
    select {{ chave | join(', ') }} from hist_anteriores where valid_to >= '{{ data }}'::date
),

{# Uma linha por chave e dia processado: presente com os valores, ou ausente. #}
hist_linha_do_tempo as (
    select
        {% for c in chave %}k.{{ c }}, {% endfor %}
        d.dia,
        {% for c in atributos %}v.{{ c }}, {% endfor %}
        v.dia is not null as presente
    from hist_chaves as k
    cross join hist_dias as d
    left join hist_vistas as v
        on v.dia = d.dia{% for c in chave %} and v.{{ c }} = k.{{ c }}{% endfor %}

    where not exists (
        select 1 from {{ quarentena }} as q
        where q.data_particao = d.dia{% for c in chave %} and q.{{ c }} = k.{{ c }}{% endfor %}

    )
),

hist_eventos as (
    select {{ colunas }}, valid_from as dia, processamento_origem, true as presente
    from hist_anteriores
    where valid_to >= '{{ data }}'::date
    union all
    select {{ colunas }}, dia, dia as processamento_origem, presente
    from hist_linha_do_tempo
),

{# Abre versão a chave que aparece, ou que mudou uma coluna versionada; encerra a que sumiu. #}
hist_marcadas as (
    select
        *,
        presente and (
            not coalesce(lag(presente) over ({{ por_chave }}), false)
            {%- for c in versionadas %}
            or {{ c }} is distinct from lag({{ c }}) over ({{ por_chave }})
            {%- endfor %}
        ) as inicia,
        not presente and coalesce(lag(presente) over ({{ por_chave }}), false) as encerra
    from hist_eventos
),

hist_marcos as (
    select *, lead(dia) over ({{ por_chave }}) as proximo_marco
    from hist_marcadas
    where inicia or encerra
),

hist_versoes as (
    select {{ colunas }}, processamento_origem, dia as valid_from,
        coalesce(proximo_marco, '9999-12-31'::date) as valid_to
    from hist_marcos
    where inicia
    union all
    select {{ colunas }}, processamento_origem, valid_from, valid_to
    from hist_anteriores
    where valid_to < '{{ data }}'::date
)
{%- endmacro %}

{# Falha quando duas versões da mesma chave valem no mesmo dia, ou quando um intervalo é vazio. #}
{% test intervalos_sem_sobreposicao(model, chave) %}
select *
from (
    select
        {{ chave | join(', ') }}, valid_from, valid_to,
        lead(valid_from) over (partition by {{ chave | join(', ') }} order by valid_from) as proximo
    from {{ model }}
)
where valid_from >= valid_to or proximo < valid_to
{% endtest %}
