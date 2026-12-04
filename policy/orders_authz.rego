package orders_authz

import rego.v1

valid_regions := {"NORTH", "CENTRAL", "SOUTH"}

default allow := false

known_principal if {
    input.principal != null
    input.principal.principal_id == input.request.principal_id
}

allow if {
    known_principal
    input.principal.role == "agent"
    input.request.action == "read"
    input.request.resource == "orders_agent"
    input.principal.region in valid_regions
    input.request.region == input.principal.region
}

reason := "UNKNOWN_PRINCIPAL" if {
    not known_principal
} else := "ROLE_DENIED" if {
    input.principal.role != "agent"
} else := "ACTION_DENIED" if {
    input.request.action != "read"
} else := "RESOURCE_DENIED" if {
    input.request.resource != "orders_agent"
} else := "REGION_DENIED" if {
    not allow
} else := "ALLOW_REGION"

region := input.principal.region if {
    allow
}
