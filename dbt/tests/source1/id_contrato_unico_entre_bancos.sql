{# As sources 3, 4, 5, 7 e 8 ligam o contrato só pelo `id_contrato` (premissa do LLD dos marts). #}
{{ config(severity='error') }}

select id_contrato
from {{ ref('int_hist_contrato') }}
group by id_contrato
having count(distinct banco) > 1
